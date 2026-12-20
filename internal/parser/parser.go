// Package parser parses one Gora app and validates literal values.
package parser

import (
	"encoding/json"
	"net/http"
	"regexp"
	"strconv"
	"strings"

	"github.com/goralang/Gora/internal/ast"
	"github.com/goralang/Gora/internal/diag"
	"github.com/goralang/Gora/internal/lexer"
)

// Layout records token roles that cannot be inferred from whitespace alone.
type Layout struct {
	Line, Prefix, Tight map[int]bool
}

type parser struct {
	tokens []lexer.Token
	layout *Layout
}

func (p *parser) line() {
	if p.layout != nil {
		p.layout.Line[p.tokens[0].Offset] = true
	}
}
func (p *parser) tight() {
	if p.layout != nil {
		p.layout.Tight[p.tokens[0].Offset] = true
	}
}
func (p *parser) prefix() {
	if p.layout != nil {
		p.layout.Prefix[p.tokens[0].Offset] = true
	}
}

// Formatting accepts either an entry or a library without loading dependencies.
func Formatting(source string) ([]lexer.Token, *Layout, error) {
	tokens, err := lexer.Scan(source)
	if err != nil {
		return nil, nil, err
	}
	hints := func() *Layout { return &Layout{Line: map[int]bool{}, Prefix: map[int]bool{}, Tight: map[int]bool{}} }
	layout := hints()
	_, err = parse(tokens, layout, false)
	if err != nil {
		lib := hints()
		_, libErr := parse(tokens, lib, true)
		// An explicit pub declaration selects the library grammar for errors too.
		entryErr, _ := err.(*diag.Error)
		if libErr == nil || (entryErr != nil && entryErr.Code == "E076") {
			return tokens, lib, libErr
		}
	}
	return tokens, layout, err
}

func (p *parser) peek() string { return p.tokens[0].Text }

func (p *parser) take() {
	p.tokens = p.tokens[1:]
}

func (p *parser) fail(code, arg string) error {
	return &diag.Error{Code: code, Offset: p.tokens[0].Offset, Arg: arg}
}

func (p *parser) expect(s string) error {
	if p.peek() != s {
		if s == "}" || s == ")" || s == "]" {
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
	return parse(tokens, nil, false)
}

// ParseLibrary places token positions in the build's disjoint source ranges.
func ParseLibrary(source string, base int) (*ast.Module, error) {
	tokens, err := lexer.Scan(source)
	if err != nil {
		if d, ok := err.(*diag.Error); ok {
			d.Offset += base
		}
		return nil, err
	}
	for i := range tokens {
		tokens[i].Offset += base
	}
	app, err := parse(tokens, nil, true)
	if err != nil {
		return nil, err
	}
	return &app.Module, nil
}

func parse(tokens []lexer.Token, layout *Layout, library bool) (*ast.App, error) {
	var err error
	p := parser{tokens: tokens, layout: layout}
	app := &ast.App{}
	for p.peek() == "import" && p.tokens[1].Text != "(" && p.tokens[1].Text != "=" {
		p.line()
		p.take()
		if !ident(p.peek()) {
			return nil, p.fail("E005", "module alias")
		}
		imp := ast.Import{Alias: p.peek(), Offset: p.tokens[0].Offset}
		p.take()
		path, ok := p.literal()
		if !ok {
			return nil, p.fail("E005", "module path literal")
		}
		imp.Path, imp.PathOffset = path, p.tokens[0].Offset
		p.take()
		app.Imports = append(app.Imports, imp)
	}
	for p.peek() == "type" || p.peek() == "let" || ident(p.peek()) {
		p.line()
		public := p.peek() == "pub" && p.tokens[1].Text != "(" && p.tokens[1].Text != "="
		if public {
			if !library {
				return nil, p.fail("E076", "pub")
			}
			p.take()
		}
		if library && p.peek() != "type" && (!ident(p.peek()) || p.peek() == "main" || p.tokens[1].Text != "(") {
			return nil, p.fail("E076", p.peek())
		}
		if p.peek() == "type" {
			typ, err := p.typeDecl()
			if err != nil {
				return nil, err
			}
			typ.Public = public
			app.Types = append(app.Types, typ)
			continue
		}
		// Declaration keywords remain legal as function and variable names.
		kind := p.peek()
		if (kind == "view" || kind == "layout" || kind == "component") && p.tokens[1].Text != "(" && p.tokens[1].Text != "=" {
			p.take()
			if !ident(p.peek()) {
				return nil, p.fail("E005", kind+" name")
			}
			decl := ast.View{Kind: kind, Name: p.node()}
			if kind == "view" && p.peek() == "layout" {
				p.take()
				if !ident(p.peek()) {
					return nil, p.fail("E005", "layout name")
				}
				decl.Layout = p.node()
			}
			if err := p.expect("=>"); err != nil {
				return nil, err
			}
			if p.peek() == "file" {
				p.take()
				if !strings.HasPrefix(p.peek(), `"`) {
					return nil, p.fail("E005", "view file path literal")
				}
				decl.File = p.node()
			} else {
				if !strings.HasPrefix(p.peek(), `"`) {
					return nil, p.fail("E005", "HTML string literal")
				}
				decl.HTML = p.node()
			}
			app.Views = append(app.Views, decl)
			continue
		}
		if ident(p.peek()) && p.tokens[1].Text == "(" {
			fn, err := p.function()
			if err != nil {
				return nil, err
			}
			fn.Public = public
			app.Functions = append(app.Functions, fn)
		} else {
			stmt, err := p.binding()
			if err != nil {
				return nil, err
			}
			app.Globals = append(app.Globals, stmt)
		}
	}
	if library && p.peek() != "" {
		return nil, p.fail("E076", p.peek())
	}
	if p.peek() == "" {
		if library {
			return app, nil
		}
		for _, fn := range app.Functions {
			if fn.Name == "main" {
				return app, nil
			}
		}
	}
	p.line()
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
	mux := http.NewServeMux()
	for p.peek() == "GET" || p.peek() == "POST" || p.peek() == "static" || p.peek() == "cors" {
		p.line()
		if p.peek() == "cors" {
			p.take()
			raw, ok := p.literal()
			origin := corsOrigin(raw)
			if !ok || origin == "" {
				return nil, p.fail("E051", "")
			}
			if seen[origin] {
				return nil, p.fail("E052", origin)
			}
			seen[origin] = true
			app.Origins = append(app.Origins, origin)
			p.take()
			continue
		}
		if p.peek() == "static" {
			mount, err := p.static(seen, mux)
			if err != nil {
				return nil, err
			}
			app.Statics = append(app.Statics, mount)
			continue
		}
		r, err := p.route(seen, mux)
		if err != nil {
			return nil, err
		}
		app.Routes = append(app.Routes, r)
	}
	if len(app.Routes) == 0 && len(app.Statics) == 0 {
		return nil, p.fail("E005", "GET / POST / static")
	}
	if p.peek() != "" && p.peek() != "}" {
		return nil, p.fail("E004", p.peek())
	}
	p.line()
	if err = p.expect("}"); err != nil {
		return nil, err
	}
	if p.peek() != "" {
		return nil, p.fail("E004", p.peek())
	}
	return app, nil
}

var segmentPattern = regexp.MustCompile("^[a-zA-Z0-9_-]+$")
var keyPattern = regexp.MustCompile("^[a-zA-Z_][a-zA-Z0-9_]*$")

// ServeMux reports ambiguous patterns by panicking at registration. Validate
// with the same matcher here so the diagnostic points at the second route.
func register(mux *http.ServeMux, pattern string) (ok bool) {
	defer func() {
		if recover() != nil {
			ok = false
		}
	}()
	mux.Handle(pattern, http.NotFoundHandler())
	return true
}

func (p *parser) register(seen map[string]bool, mux *http.ServeMux, pattern string) error {
	if seen[pattern] {
		return p.fail("E009", pattern)
	}
	if !register(mux, pattern) {
		return p.fail("E031", pattern)
	}
	seen[pattern] = true
	return nil
}

func (p *parser) static(seen map[string]bool, mux *http.ServeMux) (ast.Static, error) {
	var m ast.Static
	p.take()
	prefix, ok := p.literal()
	if !ok || !strings.HasPrefix(prefix, "/") {
		return m, p.fail("E007", "")
	}
	for _, part := range strings.Split(prefix[1:], "/") {
		if !segmentPattern.MatchString(part) {
			return m, p.fail("E007", "")
		}
	}
	m.Pattern = "GET " + prefix + "/{file...}"
	if err := p.register(seen, mux, m.Pattern); err != nil {
		return m, err
	}
	p.take()
	if err := p.expect("=>"); err != nil {
		return m, err
	}
	m.Offset = p.tokens[0].Offset
	dir, ok := p.literal()
	if !ok {
		return m, p.fail("E048", "")
	}
	for _, part := range strings.Split(dir, "/") {
		if !segmentPattern.MatchString(part) {
			return m, p.fail("E048", "")
		}
	}
	m.Directory = dir
	p.take()
	return m, nil
}

func (p *parser) route(seen map[string]bool, mux *http.ServeMux) (ast.Route, error) {
	r := ast.Route{Method: p.peek()}
	p.take()
	path, ok := p.literal()
	if !ok || !strings.HasPrefix(path, "/") {
		return r, p.fail("E007", "")
	}
	r.Path = path
	segments := strings.Split(path[1:], "/")
	names := map[string]bool{}
	if path == "/" {
		segments[0] = "{$}"
	} else {
		for i, part := range segments {
			if strings.HasPrefix(part, ":") {
				name := part[1:]
				if !keyPattern.MatchString(name) || name == "json" || names[name] {
					return r, p.fail("E030", name)
				}
				names[name] = true
				r.Params = append(r.Params, name)
				segments[i] = "{" + name + "}"
			} else if !segmentPattern.MatchString(part) {
				return r, p.fail("E007", "")
			}
		}
	}
	r.Pattern = r.Method + " /" + strings.Join(segments, "/")
	if err := p.register(seen, mux, r.Pattern); err != nil {
		return r, err
	}
	p.take()
	if p.peek() == "(" {
		p.take()
		if !ident(p.peek()) {
			return r, p.fail("E005", "identifier")
		}
		r.Request = p.peek()
		p.take()
		if err := p.expect(")"); err != nil {
			return r, err
		}
	}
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
		// Only these token pairs start a page. All other uses are expressions.
		inline := p.peek() == "html" && strings.HasPrefix(p.tokens[1].Text, `"`)
		named := p.peek() == "view" && ident(p.tokens[1].Text)
		if inline || named {
			p.take()
			target := p.node()
			if named {
				r.View = target
			} else {
				r.HTML = target
			}
			r.Value = &ast.Expr{Text: "{", Fields: []ast.Field{}, Offset: target.Offset}
			if p.peek() == "," {
				p.take()
				r.Value.Offset = p.tokens[0].Offset
				if err := p.expect("{"); err != nil {
					return nil, err
				}
				return r, p.object(r.Value, 0)
			}
			return r, nil
		}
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
			key, offset := p.peek(), p.tokens[0].Offset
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
			r.Fields = append(r.Fields, ast.Field{Key: key, Offset: offset, Value: val})
			if p.peek() != "," {
				break
			}
			p.take()
		}
	}
	return p.expect("}")
}

func (p *parser) typeDecl() (ast.Type, error) {
	p.take()
	typ := ast.Type{Name: p.peek(), Offset: p.tokens[0].Offset}
	if !ident(typ.Name) {
		return typ, p.fail("E005", "identifier")
	}
	p.take()
	if err := p.expect("{"); err != nil {
		return typ, err
	}
	seen := map[string]bool{}
	for {
		key := p.peek()
		if !keyPattern.MatchString(key) {
			return typ, p.fail("E005", "identifier")
		}
		if seen[key] {
			return typ, p.fail("E010", key)
		}
		seen[key] = true
		field := ast.TypeField{Name: key, Offset: p.tokens[0].Offset}
		p.take()
		if p.peek() == ":" {
			p.take()
			kind, at, err := p.typeName("identifier")
			if err != nil {
				return typ, err
			}
			field.Kind, field.KindOffset = kind, at
		}
		typ.Fields = append(typ.Fields, field)
		if p.peek() != "," {
			break
		}
		p.take()
	}
	return typ, p.expect("}")
}
