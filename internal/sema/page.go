package sema

import (
	"html/template"
	"io"
	"regexp"
	"strings"

	"github.com/goralang/Gora/internal/ast"
	"github.com/goralang/Gora/internal/diag"
	"github.com/goralang/Gora/internal/value"
)

var placeholder = regexp.MustCompile(`^\.([a-zA-Z_][a-zA-Z0-9_]*)}}`)

type pageTemplate struct {
	text string
	keys []string // first occurrence order for deterministic diagnostics
	used map[string]bool
	tmpl *template.Template
}

// Inline pages and named views share literal validation and escaping.
// No data from a call site enters the template source.
func (p *program) preparePage(literal *ast.Expr) (*pageTemplate, error) {
	if page := p.templates[literal]; page != nil {
		return page, nil
	}
	text, err := stringLiteral(literal)
	if err != nil {
		return nil, err
	}
	return p.compilePage(literal, text, "")
}

func (p *program) compilePage(literal *ast.Expr, text, path string) (*pageTemplate, error) {
	page := &pageTemplate{text: text, used: make(map[string]bool)}
	invalid := func(pos int) error {
		d := &diag.Error{Code: "E046", Offset: literal.Offset}
		if path != "" {
			d.Template = &diag.TemplateLocation{Path: path, Source: text, Offset: pos}
		}
		return d
	}
	last := 0
	rest := page.text
	for {
		_, tail, ok := strings.Cut(rest, "{{")
		if !ok {
			break
		}
		last = len(text) - len(tail) - 2
		match := placeholder.FindStringSubmatch(tail)
		if match == nil {
			return nil, invalid(last)
		}
		key := match[1]
		if !page.used[key] {
			page.used[key] = true
			page.keys = append(page.keys, key)
		}
		rest = tail[len(match[0]):]
	}
	if len(page.keys) > 0 {
		var err error
		page.tmpl, err = template.New("page").Option("missingkey=error").Parse(page.text)
		if err != nil {
			return nil, invalid(last)
		}
		// Force contextual escaping checks without evaluating any application code.
		dummy := make(map[string]string, len(page.keys))
		for _, key := range page.keys {
			dummy[key] = ""
		}
		if err := page.tmpl.Execute(io.Discard, dummy); err != nil {
			if e, ok := err.(*template.Error); ok {
				if e.Node != nil {
					if pos := int(e.Node.Position()); pos >= 0 && pos <= len(text) {
						last = pos
					}
				} else if e.ErrorCode == template.ErrEndContext {
					last = len(text)
				}
			}
			return nil, invalid(last)
		}
	}
	p.templates[literal] = page
	return page, nil
}

func (s scope) page(r *ast.Return, fields map[string]any) (any, error) {
	page, err := s.preparePage(r.HTML)
	if err != nil {
		return nil, err
	}
	offset := r.HTML.Offset
	if r.View != nil {
		offset = r.View.Offset
	}
	for _, key := range page.keys {
		if _, ok := fields[key]; !ok {
			return nil, problem("E047", offset, key)
		}
	}
	for _, field := range r.Value.Fields {
		if !page.used[field.Key] {
			return nil, problem("E047", field.Offset, field.Key)
		}
		if !value.IsScalar(fields[field.Key]) {
			return nil, problem("E014", field.Value.Offset, field.Key)
		}
	}
	if s.checking {
		if page.tmpl != nil {
			s.pages = append(s.pages, r.HTML)
		}
		return true, nil
	}
	// Literal-only pages preserve comments and markup byte for byte.
	body := page.text
	if page.tmpl != nil {
		body, err = value.RenderPage(page.tmpl, fields, s.budget)
		if err != nil && err != io.ErrShortWrite {
			return nil, problem("E046", r.HTML.Offset, "")
		}
	}
	if err == io.ErrShortWrite || len(body) > s.budget {
		return nil, problem("E018", offset, "")
	}
	s.budget -= len(body)
	return Route{Status: r.Status, HTML: &body}, nil
}
