package sema

import (
	"github.com/goralang/Gora/internal/ast"
	"github.com/goralang/Gora/internal/diag"
	"github.com/goralang/Gora/internal/value"
)

type result struct {
	signature *ast.ResultType // a call with both branches known during validation
	dynamic   bool            // payloads lost through reassignment
	success   bool
	value     any
}

// A nil placeholder means the type is not known yet during validation.
func scalar(v any) bool { return value.IsScalar(v) }

func (s scope) construct(e *ast.Expr, depth int, typedReturn bool) (any, error) {
	if len(e.Args) != 1 {
		return nil, problem("E022", e.Offset, e.Text)
	}
	v, err := s.eval(e.Args[0], depth+1)
	if err != nil {
		return nil, err
	}
	if e.Text == "err" && !typedReturn {
		if _, ok := v.(string); !ok && v != nil {
			return nil, problem("E027", e.Args[0].Offset, "")
		}
		if s.checking && v == nil {
			v = ""
		}
	}
	return result{success: e.Text == "ok", value: value.Snapshot(v)}, nil
}

// A direct constructor only supplies one branch. Forwarding an annotated
// call must preserve both possible payloads, even in an unused function.
func (s scope) checkResult(e *ast.Expr, v any) error {
	if s.checking && v == nil {
		return nil
	}
	r, ok := v.(result)
	if !ok {
		return problem("E074", e.Offset, "")
	}
	if r.dynamic {
		return nil
	}
	mismatch := func(branch, want, got string, at int) error {
		return &diag.Error{Code: "E075", Offset: at, Arg: branch, Expected: want, Actual: got}
	}
	if sig := r.signature; sig != nil {
		if sig.OK != s.returns.OK {
			return mismatch("ok", s.returns.OK, sig.OK, e.Offset)
		}
		if sig.Err != s.returns.Err {
			return mismatch("err", s.returns.Err, sig.Err, e.Offset)
		}
		return nil
	}
	branch, kind := "err", s.returns.Err
	if r.success {
		branch, kind = "ok", s.returns.OK
	}
	if r.value != nil && !value.MatchesType(r.value, kind) {
		at := e.Offset
		if e.Text == branch && len(e.Args) == 1 {
			at = e.Args[0].Offset
		}
		return mismatch(branch, kind, fieldType(r.value), at)
	}
	return nil
}

func (s scope) match(m *ast.Match) (any, error) {
	matched, err := s.eval(m.Value, 0)
	if err != nil {
		return nil, err
	}
	r, ok := matched.(result)
	if !ok && matched != nil {
		return nil, problem("E026", m.Value.Offset, "")
	}
	allReturn := true
	for _, arm := range m.Arms {
		if !s.checking && arm.Success != r.success {
			continue
		}
		payload := r.value
		if s.checking {
			switch {
			case !ok || r.dynamic:
				payload = nil
			case r.signature != nil:
				kind := r.signature.Err
				if arm.Success {
					kind = r.signature.OK
				}
				switch kind {
				case "none":
					payload = value.None{}
				case "[]string":
					payload = []any{}
				default:
					payload = s.placeholder(kind)
				}
			case !arm.Success:
				payload = ""
			case !r.success:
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
