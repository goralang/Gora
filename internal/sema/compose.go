package sema

import (
	"encoding/json"
	"regexp"
	"strings"

	"github.com/goralang/Gora/internal/ast"
	"github.com/goralang/Gora/internal/diag"
)

type viewSource struct {
	text, path string
	offset     int
}

func (s *viewSource) problem(code string, at int, arg string) error {
	d := &diag.Error{Code: code, Offset: s.offset, Arg: arg}
	if s.path != "" {
		d.Template = &diag.TemplateLocation{Path: s.path, Source: s.text, Offset: at}
	}
	return d
}

type fragment struct {
	decl            ast.View
	src             *viewSource
	active, checked bool
}

type composer struct {
	parts                 map[string]*fragment
	remaining, references int
}

// Collect declarations first so even a layout referenced before its definition
// resolves statically. Only complete views can be returned by a route.
func (p *program) resolveViews(files *viewLoader) error {
	c := composer{parts: make(map[string]*fragment), remaining: 16 << 20, references: 100000}
	for _, decl := range p.app.Views {
		name := decl.Name
		if p.app.Port == nil {
			return problem("E054", name.Offset, name.Text)
		}
		if c.parts[name.Text] != nil {
			return problem("E012", name.Offset, name.Text)
		}
		f := &fragment{decl: decl}
		var err error
		if decl.File != nil {
			f.src, err = files.load(decl.File, p.app.Statics)
		} else {
			f.src = &viewSource{offset: decl.HTML.Offset}
			f.src.text, err = stringLiteral(decl.HTML)
		}
		if err != nil {
			return err
		}
		c.parts[name.Text] = f
	}
	type key struct {
		path   string
		inline *ast.Expr
		layout *fragment
	}
	cache := make(map[key]*ast.Expr)
	for _, decl := range p.app.Views {
		if decl.Kind != "view" {
			continue
		}
		f := c.parts[decl.Name.Text]
		var layout *fragment
		if ref := decl.Layout; ref != nil {
			layout = c.parts[ref.Text]
			if layout == nil || layout.decl.Kind != "layout" {
				return problem("E060", ref.Offset, ref.Text)
			}
		}
		k := key{f.src.path, decl.HTML, layout}
		if cache[k] == nil {
			literal, err := c.page(p, f, layout)
			if err != nil {
				return err
			}
			cache[k] = literal
		}
		p.views[decl.Name.Text] = cache[k]
	}
	// Unused fragments must also be valid. Check layouts with an empty slot.
	for _, decl := range p.app.Views {
		f := c.parts[decl.Name.Text]
		if decl.Kind != "view" && !f.checked {
			if _, err := c.page(p, f, nil); err != nil {
				return err
			}
		}
	}
	return nil
}

func (c *composer) page(p *program, f, layout *fragment) (*ast.Expr, error) {
	src := f.src
	text := src.text
	literal := f.decl.HTML
	// Plain views keep their original literal and do not spend the expansion budget.
	invalid := func(pos int, code string) error { return src.problem(code, pos, "") }
	composed := strings.Contains(text, "{{component") || strings.Contains(text, "{{content")
	if layout != nil || f.decl.Kind != "view" || composed {
		out := expansion{composer: c}
		root := f
		var body *fragment
		if layout != nil {
			root, body = layout, f
		}
		if err := out.expand(root, body, nil, 0); err != nil {
			return nil, err
		}
		text = out.buf.String()
		invalid = out.invalid
		literal = nil
	}
	if literal == nil {
		// Keep the generator's normal JSON string literal representation.
		quoted, err := json.Marshal(text)
		if err != nil {
			return nil, err
		}
		literal = &ast.Expr{Text: string(quoted), Offset: src.offset}
	}
	if _, err := p.compilePage(literal, text, true, invalid); err != nil {
		return nil, err
	}
	return literal, nil
}

// Record original byte ranges so contextual escaping errors in the combined
// HTML still identify the right file. Never splice in application data.
type sourceSpan struct {
	src           *viewSource
	start, offset int
}

type expansion struct {
	*composer
	buf   strings.Builder
	spans []sourceSpan
}

func (e *expansion) invalid(pos int, code string) error {
	for i := len(e.spans) - 1; i >= 0; i-- {
		s := e.spans[i]
		if pos >= s.start {
			return s.src.problem(code, min(len(s.src.text), s.offset+pos-s.start), "")
		}
	}
	return problem(code, 0, "")
}

func (e *expansion) write(src *viewSource, at int, text string) error {
	if text == "" {
		return nil
	}
	if len(text) > e.remaining {
		return src.problem("E066", at, "")
	}
	// A delimiter must not be synthesized across fragment boundaries.
	if n := e.buf.Len(); n > 0 && e.buf.String()[n-1] == '{' && text[0] == '{' {
		return src.problem("E046", at, "")
	}
	e.remaining -= len(text)
	e.spans = append(e.spans, sourceSpan{src, e.buf.Len(), at})
	e.buf.WriteString(text)
	return nil
}

var partName = regexp.MustCompile(`^[a-zA-Z_][a-zA-Z0-9_]*$`)

// Without bindings a component shares its caller's field names. An explicit
// mapping is exhaustive and may only rename fields, never evaluate expressions.
type bindings struct {
	parent *bindings
	target *fragment
	caller *viewSource
	at     int
	names  map[string]string
	used   map[string]bool
}

func (b *bindings) resolve(name string) (string, error) {
	for ; b != nil; b = b.parent {
		next, ok := b.names[name]
		if !ok {
			return "", b.caller.problem("E065", b.at, b.target.decl.Name.Text+"."+name)
		}
		b.used[name] = true
		// An empty target denotes the caller's current list item.
		if next == "" {
			return "", nil
		}
		name = next
	}
	return name, nil
}

func (e *expansion) component(src *viewSource, at int, words []string, args *bindings, depth int, inList bool) error {
	if len(words) < 2 || !partName.MatchString(words[1]) {
		return src.problem("E064", at, "component")
	}
	name := words[1]
	child := e.parts[name]
	if child == nil || child.decl.Kind != "component" {
		return src.problem("E061", at, name)
	}
	if child.active {
		return src.problem("E063", at, name)
	}
	if depth >= 32 || e.references == 0 {
		return src.problem("E066", at, name)
	}
	e.references--
	if len(words) == 2 {
		return e.expand(child, nil, args, depth+1)
	}
	b := &bindings{parent: args, target: child, caller: src, at: at, names: map[string]string{}, used: map[string]bool{}}
	for _, pair := range words[2:] {
		key, val, ok := strings.Cut(pair, "=.")
		_, duplicate := b.names[key]
		if !ok || !partName.MatchString(key) || (val != "" && !partName.MatchString(val)) || duplicate {
			return src.problem("E064", at, pair)
		}
		if val == "" && !inList {
			return src.problem("E068", at, "")
		}
		b.names[key] = val
	}
	if err := e.expand(child, nil, b, depth+1); err != nil {
		return err
	}
	if len(b.used) != len(b.names) {
		for _, pair := range words[2:] {
			key, _, _ := strings.Cut(pair, "=.")
			if !b.used[key] {
				return src.problem("E065", at, name+"."+key)
			}
		}
	}
	return nil
}

func (e *expansion) expand(f, body *fragment, args *bindings, depth int) error {
	f.active = true
	defer func() { f.active = false }()
	src := f.src
	text := src.text
	var blocks viewBlocks
	slot := false
	start := 0
	for pos := 0; pos < len(text); {
		i := strings.Index(text[pos:], "{{")
		if i < 0 {
			break
		}
		at := pos + i
		action, _, ok := strings.Cut(text[at+2:], "}}")
		if !ok {
			return src.problem("E046", at, "")
		}
		pos = at + len(action) + 4
		if op, name, valid := viewAction(action); valid {
			inList := blocks.item()
			if code := blocks.step(op, at); code != "" {
				return src.problem(code, at, "")
			}
			if op == "else" || op == "end" {
				continue
			}
			if name == "" && !inList {
				return src.problem("E068", at, "")
			}
			if args == nil || name == "" {
				continue
			}
			key, err := args.resolve(name)
			if err != nil {
				return err
			}
			if key == name {
				continue
			}
			if err := e.write(src, start, text[start:at]); err != nil {
				return err
			}
			if err := e.write(src, at, "{{"+action[:len(action)-len(name)]+key+"}}"); err != nil {
				return err
			}
			start = pos
			continue
		}
		if err := e.write(src, start, text[start:at]); err != nil {
			return err
		}
		switch {
		case action == "content":
			if slot || f.decl.Kind != "layout" {
				return src.problem("E062", at, "")
			}
			slot = true
			if body != nil {
				if err := e.expand(body, nil, nil, depth); err != nil {
					return err
				}
			}
		case action == "component" || strings.HasPrefix(action, "component "):
			if err := e.component(src, at, strings.Fields(action), args, depth, blocks.item()); err != nil {
				return err
			}
		default:
			return src.problem("E046", at, "")
		}
		start = pos
	}
	if n := len(blocks.stack); n > 0 {
		return src.problem("E067", blocks.stack[n-1].at, "")
	}
	if f.decl.Kind == "layout" && !slot {
		return src.problem("E062", len(text), "")
	}
	f.checked = true
	return e.write(src, start, text[start:])
}
