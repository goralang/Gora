// Package sema resolves names and evaluates the request-independent language subset.
package sema

import (
	"reflect"

	"github.com/goralang/Gora/internal/ast"
	"github.com/goralang/Gora/internal/diag"
)

// Service contains only validated values ready for JSON encoding.
type Service struct {
	Port   int
	Routes []Route
}
type Route struct {
	Path   string
	Status int
	Body   map[string]any
}

type binding struct {
	value   any // int64, bool or string
	mutable bool
}

type scope struct {
	local, globals map[string]binding
	budget         *int
}

func problem(code string, offset int, arg string) error {
	return &diag.Error{Code: code, Offset: offset, Arg: arg}
}

func Check(app *ast.App) (*Service, error) {
	// Bound the expansion of repeated concatenations and repeated JSON fields.
	budget := 16 << 20
	file := scope{local: make(map[string]binding), budget: &budget}
	if err := file.execute(app.Globals); err != nil {
		return nil, err
	}
	v, err := file.eval(app.Port, 0)
	if err != nil {
		return nil, err
	}
	port, ok := v.(int64)
	if !ok || port < 1 || port > 65535 {
		return nil, problem("E006", app.Port.Offset, "")
	}
	service := &Service{Port: int(port)}
	for _, r := range app.Routes {
		handler := scope{local: make(map[string]binding), globals: file.local, budget: &budget}
		if err := handler.execute(r.Statements); err != nil {
			return nil, err
		}
		body := make(map[string]any)
		for _, f := range r.Fields {
			value, err := handler.eval(f.Value, 0)
			if err != nil {
				return nil, err
			}
			if text, ok := value.(string); ok {
				budget -= len(text)
				if budget < 0 {
					return nil, problem("E018", f.Value.Offset, "")
				}
			}
			body[f.Key] = value
		}
		service.Routes = append(service.Routes, Route{Path: r.Path, Status: r.Status, Body: body})
	}
	return service, nil
}

func (s scope) execute(stmts []ast.Statement) error {
	for _, stmt := range stmts {
		name := stmt.Name
		b, exists := s.local[name]
		if stmt.Declare {
			if exists {
				return problem("E012", stmt.Offset, name)
			}
			b.mutable = stmt.Mutable
		} else if !exists {
			if _, global := s.globals[name]; global {
				return problem("E017", stmt.Offset, name)
			}
			return problem("E011", stmt.Offset, name)
		} else if !b.mutable {
			return problem("E013", stmt.Offset, name)
		}
		v, err := s.eval(stmt.Value, 0)
		if err != nil {
			return err
		}
		if exists && reflect.TypeOf(b.value) != reflect.TypeOf(v) {
			return problem("E014", stmt.Offset, name)
		}
		b.value = v
		s.local[name] = b
	}
	return nil
}
