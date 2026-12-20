package sema

import (
	"html/template"
	"io"
	"regexp"
	"strings"

	"github.com/goralang/Gora/internal/ast"
	"github.com/goralang/Gora/internal/value"
)

var placeholder = regexp.MustCompile(`^\.([a-zA-Z_][a-zA-Z0-9_]*)}}`)

// Only a single named field is legal in each action. Check this before
// passing the literal to html/template for contextual escaping.
func (s scope) page(r *ast.Return, fields map[string]any) (any, error) {
	literal, err := s.atom(r.HTML)
	if err != nil {
		return nil, err
	}
	text := literal.(string)
	invalid := problem("E046", r.HTML.Offset, "")
	used := make(map[string]bool)
	rest := text
	for {
		_, tail, ok := strings.Cut(rest, "{{")
		if !ok {
			break
		}
		match := placeholder.FindStringSubmatch(tail)
		if match == nil {
			return nil, invalid
		}
		key := match[1]
		if _, exists := fields[key]; !exists {
			return nil, problem("E047", r.HTML.Offset, key)
		}
		used[key] = true
		rest = tail[len(match[0]):]
	}
	for _, f := range r.Value.Fields {
		if !used[f.Key] {
			return nil, problem("E047", f.Value.Offset, f.Key)
		}
		if !value.IsScalar(fields[f.Key]) {
			return nil, problem("E014", f.Value.Offset, f.Key)
		}
	}
	if len(used) == 0 {
		// Literal-only pages preserve comments and markup byte for byte.
		if !s.checking {
			s.budget -= len(text)
			if s.budget < 0 {
				return nil, problem("E018", r.HTML.Offset, "")
			}
		}
		return Route{Status: r.Status, HTML: &text}, nil
	}
	page, err := template.New("page").Option("missingkey=error").Parse(text)
	if err != nil {
		return nil, invalid
	}
	if s.checking {
		// Execute with small stand-ins to force the standard library's
		// context checks even for branches not selected at compile time.
		for k := range fields {
			fields[k] = ""
		}
		if page.Execute(io.Discard, fields) != nil {
			return nil, invalid
		}
		s.pages = append(s.pages, r.HTML)
		return true, nil
	}
	body, err := value.RenderPage(page, fields, s.budget)
	if err != nil {
		if err == io.ErrShortWrite {
			return nil, problem("E018", r.HTML.Offset, "")
		}
		return nil, invalid
	}
	s.budget -= len(body)
	return Route{Status: r.Status, HTML: &body}, nil
}
