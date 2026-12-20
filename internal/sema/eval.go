package sema

import (
	"encoding/json"
	"math/big"
	"reflect"
	"strconv"

	"github.com/goralang/Gora/internal/ast"
	"github.com/goralang/Gora/internal/value"
)

func stringLiteral(e *ast.Expr) (string, error) {
	var str string
	if err := json.Unmarshal([]byte(e.Text), &str); err != nil {
		return "", problem("E004", e.Offset, e.Text)
	}
	return str, nil
}

func (s scope) atom(e *ast.Expr) (any, error) {
	t := e.Text
	switch {
	case t == "none":
		return value.None{}, nil
	case t[0] == '"':
		return stringLiteral(e)
	case t == "true" || t == "false":
		return t == "true", nil
	case t[0] >= '0' && t[0] <= '9':
		n, err := strconv.ParseInt(t, 10, 64)
		if err != nil {
			return nil, problem("E016", e.Offset, "")
		}
		return n, nil
	default:
		b, ok := s.lookup(t)[t]
		if !ok && s.module.ID == 0 {
			b, ok = s.globals[t]
		}
		if !ok {
			return nil, problem("E011", e.Offset, t)
		}
		if s.worker && b.mutable && !b.worker {
			return nil, problem("E037", e.Offset, t)
		}
		return b.value, nil
	}
}

func (s scope) eval(e *ast.Expr, depth int) (any, error) {
	s.steps--
	if depth >= 256 || s.steps < 0 {
		return nil, problem("E018", e.Offset, "")
	}
	if e.Elements != nil {
		s.literalDepth++
		if s.literalDepth > value.MaxContainerDepth {
			return nil, problem("E018", e.Offset, "")
		}
		return s.array(e, depth)
	}
	s.literalDepth = 0
	switch {
	case e.Index != nil || e.Slice:
		return s.access(e, depth)
	case e.Text == "chan" && e.Args != nil:
		if len(e.Args) != 0 {
			return nil, problem("E022", e.Offset, "chan")
		}
		if err := s.enableConcurrency(e.Offset); err != nil {
			return nil, err
		}
		return channel{}, nil
	case e.Text == "<-":
		return nil, s.checkChannel(e.Right, depth+1)
	}
	if e.Fields != nil {
		if e.Text != "{" {
			return s.call(e, depth)
		}
		return s.object(e, depth, nil)
	}
	if e.Member != "" {
		base, err := s.eval(e.Left, depth+1)
		if err != nil || base == nil {
			return nil, err
		}
		if fields, ok := base.(requestFields); ok {
			if !fields[e.Member] {
				return nil, problem("E032", e.Offset, e.Member)
			}
			if e.Member == "json" {
				if s.worker {
					return nil, problem("E039", e.Offset, "")
				}
				return nil, nil
			}
			return "", nil
		}
		if r, ok := base.(value.Record); ok {
			base = r.Fields
		}
		obj, ok := base.(map[string]any)
		if !ok {
			return nil, problem("E014", e.Offset, ".")
		}
		if s.checking && obj == nil {
			return nil, nil
		}
		member, ok := obj[e.Member]
		if !ok {
			return nil, problem("E029", e.Offset, e.Member)
		}
		return member, nil
	}
	if e.Args != nil {
		return s.call(e, depth)
	}
	if e.Right == nil {
		return s.atom(e)
	}
	// Unary minus is subtraction from zero. Its minimum literal has no positive int64 counterpart.
	var left any = int64(0)
	if e.Left != nil {
		v, err := s.eval(e.Left, depth+1)
		if err != nil {
			return nil, err
		}
		left = v
	} else if e.Right.Text == "9223372036854775808" {
		return int64(-1 << 63), nil
	}
	right, err := s.eval(e.Right, depth+1)
	if err != nil {
		return nil, err
	}
	_, ln := left.(value.None)
	_, rn := right.(value.None)
	if ln || rn {
		if e.Text == "==" {
			return ln == rn, nil
		}
		if e.Text == "!=" {
			return ln != rn, nil
		}
		return nil, problem("E014", e.Offset, e.Text)
	}
	if !scalar(left) || !scalar(right) {
		return nil, problem("E014", e.Offset, e.Text)
	}
	if s.checking {
		return operatorType(e, left, right)
	}
	if reflect.TypeOf(left) != reflect.TypeOf(right) {
		return nil, problem("E014", e.Offset, e.Text)
	}
	switch e.Text {
	case "==":
		return left == right, nil
	case "!=":
		return left != right, nil
	}
	switch x := left.(type) {
	case string:
		if e.Text == "+" {
			y := right.(string)
			s.budget -= len(x) + len(y)
			if s.budget < 0 {
				return nil, problem("E018", e.Offset, "")
			}
			return x + y, nil
		}
	case int64:
		return integer(e, x, right.(int64))
	}
	return nil, problem("E014", e.Offset, e.Text)
}

// operatorType uses zero values as type placeholders. A nil operand stands
// for a parameter or call whose type is determined during evaluation.
func operatorType(e *ast.Expr, left, right any) (any, error) {
	if left != nil && right != nil && reflect.TypeOf(left) != reflect.TypeOf(right) {
		return nil, problem("E014", e.Offset, e.Text)
	}
	if left == nil {
		left = right
	}
	switch e.Text {
	case "==", "!=":
		return false, nil
	case "+":
		switch left.(type) {
		case nil:
			return nil, nil
		case string:
			return "", nil
		}
	}
	if _, ok := left.(int64); !ok && left != nil {
		return nil, problem("E014", e.Offset, e.Text)
	}
	switch e.Text {
	case "<", ">", "<=", ">=":
		return false, nil
	default:
		return int64(0), nil
	}
}

func integer(e *ast.Expr, x, y int64) (any, error) {
	a, b := big.NewInt(x), big.NewInt(y)
	switch e.Text {
	case "<":
		return x < y, nil
	case ">":
		return x > y, nil
	case "<=":
		return x <= y, nil
	case ">=":
		return x >= y, nil
	case "+":
		a.Add(a, b)
	case "-":
		a.Sub(a, b)
	case "*":
		a.Mul(a, b)
	case "/", "%":
		if y == 0 {
			return nil, problem("E015", e.Offset, "")
		}
		if e.Text == "/" {
			a.Quo(a, b)
		} else {
			a.Rem(a, b)
		}
	default:
		return nil, problem("E014", e.Offset, e.Text)
	}
	if !a.IsInt64() {
		return nil, problem("E016", e.Offset, "")
	}
	return a.Int64(), nil
}
