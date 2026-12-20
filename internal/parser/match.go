package parser

import "github.com/goralang/Gora/internal/ast"

func (p *parser) match(route bool, depth int) (*ast.Match, error) {
	value, err := p.expression(1, 0)
	if err != nil {
		return nil, err
	}
	if err = p.expect("?"); err != nil {
		return nil, err
	}
	if err = p.expect("{"); err != nil {
		return nil, err
	}
	m := &ast.Match{Value: value}
	for i := range m.Arms {
		p.line()
		tag := p.peek()
		if tag != "ok" && tag != "err" {
			missing := "ok"
			if i == 1 && m.Arms[0].Success {
				missing = "err"
			}
			return nil, p.fail("E024", missing)
		}
		arm := &m.Arms[i]
		arm.Success = tag == "ok"
		if i == 1 && arm.Success == m.Arms[0].Success {
			return nil, p.fail("E025", tag)
		}
		p.take()
		p.tight()
		if err = p.expect("("); err != nil {
			return nil, err
		}
		if !ident(p.peek()) {
			return nil, p.fail("E005", "identifier")
		}
		arm.Name = p.peek()
		p.take()
		if err = p.expect(")"); err != nil {
			return nil, err
		}
		if err = p.expect("=>"); err != nil {
			return nil, err
		}
		if p.peek() == "{" {
			arm.Body, err = p.block(route, depth)
			if err != nil {
				return nil, err
			}
		} else {
			offset := p.tokens[0].Offset
			ret, err := p.parseReturn(route)
			if err != nil {
				return nil, err
			}
			arm.Body.Statements = []ast.Statement{{Return: ret, Offset: offset}}
		}
	}
	if p.peek() == "ok" || p.peek() == "err" {
		return nil, p.fail("E025", p.peek())
	}
	p.line()
	return m, p.expect("}")
}
