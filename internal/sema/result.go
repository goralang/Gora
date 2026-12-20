package sema

import "github.com/goralang/Gora/internal/ast"

type result struct {
	success bool
	value   any
}

// A nil placeholder means the type is not known yet during validation.
func scalar(v any) bool {
	switch v.(type) {
	case nil, int64, bool, string:
		return true
	}
	return false
}

func (s scope) object(e *ast.Expr, depth int) (any, error) {
	body := make(map[string]any, len(e.Fields))
	for _, field := range e.Fields {
		v, err := s.eval(field.Value, depth+1)
		if err != nil {
			return nil, err
		}
		if _, array := v.([]any); !array && !scalar(v) {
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
