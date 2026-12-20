package parser

import (
	"github.com/goralang/Gora/internal/ast"
	"github.com/goralang/Gora/internal/lexer"
)

func namedObject(tokens []lexer.Token) bool {
	return len(tokens) > 2 && tokens[0].Text == "{" && tokens[2].Text == ":"
}

func ident(s string) bool {
	switch s {
	case "type", "none", "print", "exit", "loop", "go", "chan", "close", "len", "ok", "err", "if", "else", "app", "let", "ret", "true", "false", "null":
		return false
	}
	return keyPattern.MatchString(s)
}

func (p *parser) node() *ast.Expr {
	t := p.tokens[0]
	p.take()
	return &ast.Expr{Text: t.Text, Offset: t.Offset}
}

func (p *parser) binding() (ast.Statement, error) {
	s := ast.Statement{Declare: p.peek() == "let"}
	if s.Declare {
		p.take()
		if p.peek() == "~" {
			s.Mutable = true
			p.take()
		}
	}
	if !ident(p.peek()) {
		return s, p.fail("E005", "identifier")
	}
	s.Offset, s.Name = p.tokens[0].Offset, p.peek()
	p.take()
	if err := p.expect("="); err != nil {
		return s, err
	}
	var err error
	s.Value, err = p.expression(1, 0)
	return s, err
}

func (p *parser) arguments(depth int, end string) ([]*ast.Expr, error) {
	if end == ")" {
		p.tight()
	}
	p.take()
	args := []*ast.Expr{}
	if p.peek() != end {
		for {
			arg, err := p.expression(1, depth+1)
			if err != nil {
				return nil, err
			}
			args = append(args, arg)
			if p.peek() != "," {
				break
			}
			p.take()
		}
	}
	return args, p.expect(end)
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
	case s == "[":
		lhs = &ast.Expr{Text: s, Offset: p.tokens[0].Offset}
		lhs.Elements, err = p.arguments(depth, "]")
	case s == "-" || s == "<-":
		p.prefix()
		lhs = p.node()
		lhs.Right, err = p.expression(4, depth+1)
	case s == "{":
		lhs = p.node()
		err = p.object(lhs, depth)
	case ident(s) || s == "len" || s == "chan" || s == "ok" || s == "err":
		lhs = p.node()
		if !ident(s) && p.peek() != "(" {
			return nil, p.fail("E005", "(")
		}
		if p.peek() == "." && len(p.tokens) > 2 && ident(p.tokens[1].Text) &&
			(p.tokens[2].Text == "(" || namedObject(p.tokens[2:])) {
			p.take()
			name := p.node()
			name.Qualifier, name.QualifierOffset = lhs.Text, lhs.Offset
			lhs = name
		}
		if p.peek() == "(" {
			lhs.Args, err = p.arguments(depth, ")")
		} else if namedObject(p.tokens) {
			p.take()
			err = p.object(lhs, depth)
		}
	case s == "none" || s == "true" || s == "false" || len(s) > 0 && (s[0] == '"' || s[0] >= '0' && s[0] <= '9'):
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
	for p.peek() == "." || p.peek() == "[" {
		if p.peek() == "[" {
			p.tight()
			sub := p.node()
			sub.Left = lhs
			if p.peek() != ".." {
				sub.Index, err = p.expression(1, depth+1)
				if err != nil {
					return nil, err
				}
			}
			if p.peek() == ".." {
				p.take()
				sub.Slice = true
				if p.peek() != "]" {
					sub.End, err = p.expression(1, depth+1)
					if err != nil {
						return nil, err
					}
				}
			}
			if err = p.expect("]"); err != nil {
				return nil, err
			}
			lhs = sub
			continue
		}
		p.take()
		if !keyPattern.MatchString(p.peek()) {
			return nil, p.fail("E005", "identifier")
		}
		member := p.node()
		member.Left = lhs
		member.Member = member.Text
		lhs = member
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
