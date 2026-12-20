package sema

import (
	"encoding/json"
	"math/big"
	"reflect"
	"strconv"

	"github.com/goralang/Gora/internal/ast"
)

func (s scope) atom(e *ast.Expr) (any, error) {
	t := e.Text
	switch {
	case t[0] == '"':
		var str string
		if err := json.Unmarshal([]byte(t), &str); err != nil {
			return nil, problem("E004", e.Offset, t)
		}
		return str, nil
	case t == "true" || t == "false":
		return t == "true", nil
	case t[0] >= '0' && t[0] <= '9':
		n, err := strconv.ParseInt(t, 10, 64)
		if err != nil {
			return nil, problem("E016", e.Offset, "")
		}
		return n, nil
	default:
		b, ok := s.local[t]
		if !ok {
			b, ok = s.globals[t]
		}
		if !ok {
			return nil, problem("E011", e.Offset, t)
		}
		return b.value, nil
	}
}

func (s scope) eval(e *ast.Expr, depth int) (any, error) {
	if depth >= 256 {
		return nil, problem("E018", e.Offset, "")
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
			*s.budget -= len(x) + len(y)
			if *s.budget < 0 {
				return nil, problem("E018", e.Offset, "")
			}
			return x + y, nil
		}
	case int64:
		return integer(e, x, right.(int64))
	}
	return nil, problem("E014", e.Offset, e.Text)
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
