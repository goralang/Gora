// Package parser parses one Gora app and validates literal values.
package parser

import (
	"encoding/json"
	"regexp"
	"strconv"

	"github.com/goralang/Gora/internal/ast"
	"github.com/goralang/Gora/internal/diag"
	"github.com/goralang/Gora/internal/lexer"
)

type parser struct{ tokens []lexer.Token }

func (p *parser) peek() string { return p.tokens[0].Text }

func (p *parser) take() {
	p.tokens = p.tokens[1:]
}

func (p *parser) fail(code, arg string) error {
	return &diag.Error{Code: code, Offset: p.tokens[0].Offset, Arg: arg}
}

func (p *parser) expect(s string) error {
	if p.peek() != s {
		if s == "}" || s == ")" {
			return p.fail("E003", s)
		}
		return p.fail("E005", s)
	}
	p.take()
	return nil
}

func (p *parser) number() int {
	s := p.peek()
	if s == "" || s[0] == '0' {
		return 0
	}
	n, err := strconv.Atoi(s)
	if err != nil {
		return 0
	}
	return n
}

func (p *parser) literal() (string, bool) {
	if text := p.peek(); len(text) == 0 || text[0] != '"' {
		return "", false
	}
	var s string
	err := json.Unmarshal([]byte(p.peek()), &s)
	return s, err == nil
}

func Parse(source string) (*ast.App, error) {
	tokens, err := lexer.Scan(source)
	if err != nil {
		return nil, err
	}
	p := parser{tokens}
	app := &ast.App{}
	for p.peek() == "let" || ident(p.peek()) {
		if ident(p.peek()) && p.tokens[1].Text == "(" {
			fn, err := p.function()
			if err != nil {
				return nil, err
			}
			app.Functions = append(app.Functions, fn)
		} else {
			stmt, err := p.binding()
			if err != nil {
				return nil, err
			}
			app.Globals = append(app.Globals, stmt)
		}
	}
	if err = p.expect("app"); err != nil {
		return nil, err
	}
	if ident(p.peek()) {
		app.Port = p.node()
	} else {
		if n := p.number(); n < 1 || n > 65535 {
			return nil, p.fail("E006", "")
		}
		app.Port = p.node()
	}
	if err = p.expect("{"); err != nil {
		return nil, err
	}
	seen := map[string]bool{}
	for p.peek() == "GET" {
		r, err := p.route(seen)
		if err != nil {
			return nil, err
		}
		app.Routes = append(app.Routes, r)
	}
	if len(app.Routes) == 0 {
		return nil, p.fail("E005", "GET")
	}
	if p.peek() != "" && p.peek() != "}" {
		return nil, p.fail("E004", p.peek())
	}
	if err = p.expect("}"); err != nil {
		return nil, err
	}
	if p.peek() != "" {
		return nil, p.fail("E004", p.peek())
	}
	return app, nil
}

var pathPattern = regexp.MustCompile("^/([a-zA-Z0-9_-]+(/[a-zA-Z0-9_-]+)*)?$")
var keyPattern = regexp.MustCompile("^[a-zA-Z_][a-zA-Z0-9_]*$")

func (p *parser) route(seen map[string]bool) (ast.Route, error) {
	var r ast.Route
	p.take() // GET
	path, ok := p.literal()
	if !ok || !pathPattern.MatchString(path) {
		return r, p.fail("E007", "")
	}
	if seen[path] {
		return r, p.fail("E009", path)
	}
	seen[path] = true
	r.Path = path
	p.take()
	if err := p.expect("=>"); err != nil {
		return r, err
	}
	var err error
	r.Body, err = p.block(true, 0)
	return r, err
}

func (p *parser) parseReturn(route bool) (*ast.Return, error) {
	if err := p.expect("ret"); err != nil {
		return nil, err
	}
	r := &ast.Return{}
	if route {
		r.Status = p.number()
		switch n := r.Status; {
		case n < 200, n > 599, n == 204, n == 205, n == 304:
			return nil, p.fail("E008", "")
		}
		p.take()
	}
	var err error
	r.Value, err = p.expression(1, 0)
	return r, err
}

func (p *parser) object(r *ast.Expr, depth int) error {
	r.Fields = []ast.Field{}
	seen := map[string]bool{}
	if p.peek() != "}" {
		for {
			key := p.peek()
			if !keyPattern.MatchString(key) {
				return p.fail("E005", "identifier")
			}
			if seen[key] {
				return p.fail("E010", key)
			}
			p.take()
			if err := p.expect(":"); err != nil {
				return err
			}
			val, err := p.expression(1, depth+1)
			if err != nil {
				return err
			}
			seen[key] = true
			r.Fields = append(r.Fields, ast.Field{Key: key, Value: val})
			if p.peek() != "," {
				break
			}
			p.take()
		}
	}
	return p.expect("}")
}
