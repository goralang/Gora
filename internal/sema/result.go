package sema

import (
	"github.com/goralang/Gora/internal/ast"
	"github.com/goralang/Gora/internal/diag"
	"github.com/goralang/Gora/internal/value"
)

type result struct {
	success bool
	value   any
}

// A nil placeholder means the type is not known yet during validation.
func scalar(v any) bool { return value.IsScalar(v) }

func fieldType(v any) string {
	switch x := v.(type) {
	case value.None:
		return "none"
	case []any:
		return "array"
	case value.Record:
		return "record " + x.Name
	case result:
		return "result"
	case channel:
		return "channel"
	case requestFields:
		return "request"
	case map[string]any:
		return "object"
	}
	return value.ScalarType(v)
}

// During validation the constructor guarantees the field's type even when
// its initializer is a parameter or a request value checked at runtime.
func fieldPlaceholder(kind string) any {
	switch kind {
	case "int":
		return int64(0)
	case "string":
		return ""
	case "bool":
		return false
	}
	return nil
}

func (s scope) object(e *ast.Expr, depth int, kinds map[string]string) (map[string]any, error) {
	body := make(map[string]any, len(e.Fields))
	for _, field := range e.Fields {
		v, err := s.eval(field.Value, depth+1)
		if err != nil {
			return nil, err
		}
		if kind := kinds[field.Key]; kind != "" {
			if s.checking && v == nil {
				v = fieldPlaceholder(kind)
			} else if actual := fieldType(v); actual != kind {
				return nil, &diag.Error{Code: "E071", Offset: field.Value.Offset, Arg: e.Text + "." + field.Key, Expected: kind, Actual: actual}
			}
		} else if _, array := v.([]any); !array && !scalar(v) {
			return nil, problem("E014", field.Value.Offset, field.Key)
		}
		body[field.Key] = v
	}
	return body, nil
}

func (s scope) construct(e *ast.Expr, depth int) (any, error) {
	if len(e.Args) != 1 {
		return nil, problem("E022", e.Offset, e.Text)
	}
	v, err := s.eval(e.Args[0], depth+1)
	if err != nil {
		return nil, err
	}
	if e.Text == "err" {
		if _, ok := v.(string); !ok && v != nil {
			return nil, problem("E027", e.Args[0].Offset, "")
		}
	}
	return result{success: e.Text == "ok", value: v}, nil
}

func (s scope) match(m *ast.Match) (any, error) {
	value, err := s.eval(m.Value, 0)
	if err != nil {
		return nil, err
	}
	r, ok := value.(result)
	if !ok && value != nil {
		return nil, problem("E026", m.Value.Offset, "")
	}
	allReturn := true
	for _, arm := range m.Arms {
		if !s.checking && arm.Success != r.success {
			continue
		}
		payload := r.value
		if s.checking {
			// An error always carries a string. A success type may depend on a call.
			if !arm.Success {
				payload = ""
			} else if !r.success {
				payload = nil
			}
		}
		child := s.child()
		child.local[arm.Name] = binding{value: payload}
		out, err := child.execute(arm.Body)
		if err != nil || !s.checking {
			return out, err
		}
		allReturn = allReturn && out != nil
	}
	if allReturn {
		return true, nil
	}
	return nil, nil
}
