package sema

import (
	"html/template"
	"io"

	"github.com/goralang/Gora/internal/ast"
	"github.com/goralang/Gora/internal/value"
)

// RuntimePage is the validated pattern and field contract for deferred rendering.
type RuntimePage struct {
	Literal *ast.Expr
	Pattern string
	Fields  []value.PageField
}

type pageTemplate struct {
	RuntimePage
	index map[string]int
	tmpl  *template.Template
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
	return p.compilePage(literal, text, false, func(_ int, code string) error { return problem(code, literal.Offset, "") })
}

func (p *program) compilePage(literal *ast.Expr, text string, named bool, invalid viewProblem) (*pageTemplate, error) {
	page := &pageTemplate{RuntimePage: RuntimePage{Literal: literal}, index: make(map[string]int)}
	last, err := page.preparePattern(text, named, invalid)
	if err != nil {
		return nil, err
	}
	if len(page.Fields) > 0 {
		page.tmpl, err = template.New("page").Option("missingkey=error").Parse(page.Pattern)
		if err != nil {
			return nil, invalid(last, "E046")
		}
		// Force contextual escaping checks without evaluating any application code.
		dummy := make(map[string]any, len(page.Fields))
		for _, field := range page.Fields {
			switch {
			case field.Weight > 0:
				dummy[field.Name] = []any{}
			case field.Boolean:
				dummy[field.Name] = false
			default:
				dummy[field.Name] = ""
			}
		}
		if err := page.tmpl.Execute(io.Discard, dummy); err != nil {
			if e, ok := err.(*template.Error); ok {
				if e.Node != nil {
					if pos := int(e.Node.Position()); pos >= 0 && pos <= len(page.Pattern) {
						last = page.sourceOffset(text, pos)
					}
				} else if e.ErrorCode == template.ErrEndContext {
					last = len(text)
				}
			}
			return nil, invalid(last, "E046")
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
	for _, rule := range page.Fields {
		key := rule.Name
		if _, ok := fields[key]; !ok {
			return nil, problem("E047", offset, key)
		}
	}
	for _, field := range r.Value.Fields {
		idx, ok := page.index[field.Key]
		if !ok {
			return nil, problem("E047", field.Offset, field.Key)
		}
		if v := fields[field.Key]; !(s.checking && v == nil) && !page.Fields[idx].Accepts(v) {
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
	body := page.Pattern
	if page.tmpl != nil {
		if !value.WithinPageBudget(page.Fields, fields) {
			return nil, problem("E018", offset, "")
		}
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
