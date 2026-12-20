package parser

import "github.com/goralang/Gora/internal/ast"

func ident(s string) bool {
	switch s {
	case "app", "let", "ret", "true", "false", "null":
		return false
	}
	return keyPattern.MatchString(s)
}

func (p *parser) node() *ast.Expr {
	t := p.tokens[0]
	p.take()
	return &ast.Expr{Text: t.Text, Offset: t.Offset}
}

func (p *parser) statements(stop string) ([]ast.Statement, error) {
	var list []ast.Statement
	for p.peek() != stop && (p.peek() == "let" || ident(p.peek())) {
		s := ast.Statement{Declare: p.peek() == "let"}
		if s.Declare {
			p.take()
			if p.peek() == "~" {
				s.Mutable = true
				p.take()
			}
		}
		if !ident(p.peek()) {
			return nil, p.fail("E005", "identifier")
		}
		s.Offset, s.Name = p.tokens[0].Offset, p.peek()
		p.take()
		if err := p.expect("="); err != nil {
			return nil, err
		}
		v, err := p.expression(1, 0)
		if err != nil {
			return nil, err
		}
		s.Value = v
		list = append(list, s)
	}
	return list, nil
}

var precedence = map[string]int{
	"==": 1, "!=": 1, "<": 1, "<=": 1, ">": 1, ">=": 1,
	"+": 2, "-": 2, "*": 3, "/": 3, "%": 3,
}

// Parse left-associative operators by giving the right operand a higher minimum.
func (p *parser) expression(minPrec, depth int) (*ast.Expr, error) {
	if depth >= 256 {
		return nil, p.fail("E018", "")
	}
	var lhs *ast.Expr
	var err error
	switch s := p.peek(); {
	case s == "(":
		p.take()
		lhs, err = p.expression(1, depth+1)
		if err == nil {
			err = p.expect(")")
		}
	case s == "-":
		lhs = p.node()
		lhs.Right, err = p.expression(4, depth+1)
	case s == "true" || s == "false" || ident(s) || len(s) > 0 && (s[0] == '"' || s[0] >= '0' && s[0] <= '9'):
		if len(s) > 1 && s[0] == '0' {
			return nil, p.fail("E004", s)
		}
		lhs = p.node()
	default:
		return nil, p.fail("E005", "expression")
	}
	if err != nil {
		return nil, err
	}
	for precedence[p.peek()] >= minPrec {
		op := p.node()
		op.Left = lhs
		op.Right, err = p.expression(precedence[op.Text]+1, depth+1)
		if err != nil {
			return nil, err
		}
		lhs = op
	}
	return lhs, nil
}
