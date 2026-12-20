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
		if s == "}" {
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
	if err = p.expect("app"); err != nil {
		return nil, err
	}
	app := &ast.App{Port: p.number()}
	if app.Port < 1 || app.Port > 65535 {
		return nil, p.fail("E006", "")
	}
	p.take()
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
	for _, s := range []string{"=>", "{", "ret"} {
		if err := p.expect(s); err != nil {
			return r, err
		}
	}
	r.Status = p.number()
	switch n := r.Status; {
	case n < 200, n > 599, n == 204, n == 205, n == 304:
		return r, p.fail("E008", "")
	}
	p.take()
	if err := p.expect("{"); err != nil {
		return r, err
	}
	if err := p.fields(&r); err != nil {
		return r, err
	}
	return r, p.expect("}") // route
}

func (p *parser) fields(r *ast.Route) error {
	r.Body = map[string]string{}
	if p.peek() != "}" {
		for {
			key := p.peek()
			if !keyPattern.MatchString(key) {
				return p.fail("E005", "identifier")
			}
			if _, exists := r.Body[key]; exists {
				return p.fail("E010", key)
			}
			p.take()
			if err := p.expect(":"); err != nil {
				return err
			}
			val, ok := p.literal()
			if !ok {
				return p.fail("E005", "string")
			}
			r.Body[key] = val
			p.take()
			if p.peek() != "," {
				break
			}
			p.take()
		}
	}
	return p.expect("}") // response object
}
