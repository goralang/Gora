package parser

import "github.com/goralang/Gora/internal/ast"

func (p *parser) function() (ast.Function, error) {
	fn := ast.Function{Name: p.peek(), Offset: p.tokens[0].Offset}
	p.take()
	p.tight()
	p.take() // opening parenthesis checked by caller
	seen := map[string]bool{}
	if p.peek() != ")" {
		for {
			name := p.peek()
			if !ident(name) {
				return fn, p.fail("E005", "identifier")
			}
			if seen[name] {
				return fn, p.fail("E012", name)
			}
			seen[name] = true
			fn.Params = append(fn.Params, name)
			p.take()
			if p.peek() != "," {
				break
			}
			p.take()
		}
	}
	if err := p.expect(")"); err != nil {
		return fn, err
	}
	if p.peek() == ":" {
		sig, err := p.resultType()
		if err != nil {
			return fn, err
		}
		fn.Result = sig
	}
	if err := p.expect("=>"); err != nil {
		return fn, err
	}
	if p.peek() == "{" {
		body, err := p.block(false, 0)
		fn.Body = body
		return fn, err
	}
	value, err := p.expression(1, 0)
	if err != nil {
		return fn, err
	}
	fn.Body.Statements = []ast.Statement{{Offset: value.Offset, Return: &ast.Return{Value: value}}}
	return fn, nil
}

func (p *parser) resultType() (*ast.ResultType, error) {
	p.take() // colon
	if err := p.expect("result"); err != nil {
		return nil, err
	}
	p.tight()
	if err := p.expect("["); err != nil {
		return nil, err
	}
	ok, offset, err := p.typeName("success type")
	if err != nil {
		return nil, err
	}
	if err := p.expect(","); err != nil {
		return nil, err
	}
	failure, at, err := p.typeName("error type")
	if err != nil {
		return nil, err
	}
	return &ast.ResultType{OK: ok, OKOffset: offset, Err: failure, ErrOffset: at}, p.expect("]")
}

func (p *parser) typeName(expected string) (string, int, error) {
	if !keyPattern.MatchString(p.peek()) {
		return "", 0, p.fail("E005", expected)
	}
	name, offset := p.peek(), p.tokens[0].Offset
	p.take()
	if p.peek() == "." {
		p.take()
		if !ident(p.peek()) {
			return "", 0, p.fail("E005", "type name")
		}
		name += "." + p.peek()
		p.take()
	}
	return name, offset, nil
}

func (p *parser) block(route bool, depth int) (ast.Block, error) {
	var b ast.Block
	if depth >= 256 {
		return b, p.fail("E018", "")
	}
	if err := p.expect("{"); err != nil {
		return b, err
	}
	for p.peek() != "" && p.peek() != "}" {
		p.line()
		var err error
		s := ast.Statement{Offset: p.tokens[0].Offset}
		switch tok := p.peek(); {
		case tok == "print" || tok == "exit":
			s.Effect = p.node()
			if p.peek() != "(" {
				return b, p.fail("E005", "(")
			}
			s.Effect.Args, err = p.arguments(0, ")")
		case tok == "loop":
			p.take()
			if !ident(p.peek()) {
				return b, p.fail("E005", "identifier")
			}
			s.Name = p.peek()
			p.take()
			if err = p.expect("in"); err != nil {
				return b, err
			}
			if s.Value, err = p.expression(1, 0); err != nil {
				return b, err
			}
			s.Loop = new(ast.Block)
			*s.Loop, err = p.block(route, depth+1)
		case tok == "go":
			p.take()
			s.Go = new(ast.Block)
			*s.Go, err = p.block(route, depth+1)
		case tok == "close":
			p.take()
			p.tight()
			if err = p.expect("("); err != nil {
				return b, err
			}
			if s.Close, err = p.expression(1, 0); err == nil {
				err = p.expect(")")
			}
		case ident(tok) && p.tokens[1].Text == "<-":
			s.Send = p.node()
			p.take()
			s.Value, err = p.expression(1, 0)
		case ident(tok) && len(p.tokens) > 2 && p.tokens[1].Text == "[" && p.tokens[2].Text == "]":
			s.Name, s.Append = tok, true
			p.take()
			p.tight()
			p.take()
			p.take()
			if err = p.expect("="); err != nil {
				return b, err
			}
			s.Value, err = p.expression(1, 0)
		case tok == "if":
			s.Branch, err = p.branch(route, depth+1)
		case tok == "ret":
			s.Return, err = p.parseReturn(route)
		case tok == "let" || ident(tok) && p.tokens[1].Text == "=":
			s, err = p.binding()
		default:
			// A subscript can start either an indexed write or a result match.
			indexed := ident(tok) && p.tokens[1].Text == "["
			lhs, parseErr := p.expression(1, 0)
			if parseErr != nil {
				return b, parseErr
			}
			if indexed && lhs.Index != nil && !lhs.Slice && lhs.Left.Offset == s.Offset && p.peek() == "=" {
				p.take()
				s.Name, s.Index = tok, lhs.Index
				s.Value, err = p.expression(1, 0)
			} else {
				s.Match, err = p.match(lhs, route, depth+1)
			}
		}
		if err != nil {
			return b, err
		}
		b.Statements = append(b.Statements, s)
	}
	p.line()
	b.End = p.tokens[0].Offset
	return b, p.expect("}")
}

func (p *parser) branch(route bool, depth int) (*ast.Branch, error) {
	if depth >= 256 {
		return nil, p.fail("E018", "")
	}
	p.take()
	cond, err := p.expression(1, 0)
	if err != nil {
		return nil, err
	}
	b := &ast.Branch{Condition: cond}
	b.Then, err = p.block(route, depth)
	if err != nil || p.peek() != "else" {
		return b, err
	}
	p.take()
	if p.peek() == "if" {
		offset := p.tokens[0].Offset
		next, err := p.branch(route, depth+1)
		b.Else.Statements = []ast.Statement{{Offset: offset, Branch: next}}
		return b, err
	}
	b.Else, err = p.block(route, depth)
	return b, err
}
