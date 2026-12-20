package sema

import (
	"github.com/goralang/Gora/internal/ast"
	"github.com/goralang/Gora/internal/value"
)

// During validation a non-nil result denotes a guaranteed return, even if
// the expression's type depends on parameters that are not yet known.
func (s scope) validate(block ast.Block) error {
	result, err := s.execute(block)
	if err != nil {
		return err
	}
	if result == nil {
		return problem("E020", block.End, "")
	}
	return nil
}

func (s scope) child() scope {
	next := s.frame(s.checking)
	next.parent = &s
	next.route, next.worker = s.route, s.worker
	next.calls = s.calls
	return next
}

func (s scope) execute(block ast.Block) (any, error) {
	var result any
	for _, stmt := range block.Statements {
		if result != nil {
			return nil, problem("E023", stmt.Offset, "")
		}
		var err error
		switch {
		case stmt.Effect != nil:
			_, err = s.builtinCall(stmt.Effect, 0)
			if stmt.Effect.Text == "exit" {
				result = true
			}
		case stmt.Loop != nil:
			result, err = s.loop(stmt)
		case stmt.Go != nil || stmt.Send != nil || stmt.Close != nil:
			err = s.concurrent(stmt)
		case stmt.Match != nil:
			result, err = s.match(stmt.Match)
		case stmt.Branch != nil:
			result, err = s.branch(stmt.Branch)
		case stmt.Return != nil:
			if s.worker {
				return nil, problem("E038", stmt.Offset, "")
			}
			result, err = s.ret(stmt.Return)
		default:
			err = s.assign(stmt)
		}
		if err != nil {
			return nil, err
		}
		if !s.checking && result != nil {
			return result, nil
		}
	}
	return result, nil
}

func (s scope) branch(b *ast.Branch) (any, error) {
	v, err := s.eval(b.Condition, 0)
	if err != nil {
		return nil, err
	}
	cond, ok := v.(bool)
	if !ok && v != nil {
		return nil, problem("E019", b.Condition.Offset, "")
	}
	if !s.checking {
		if cond {
			return s.child().execute(b.Then)
		}
		return s.child().execute(b.Else)
	}
	yes, err := s.child().execute(b.Then)
	if err != nil {
		return nil, err
	}
	no, err := s.child().execute(b.Else)
	if err != nil {
		return nil, err
	}
	if yes != nil && no != nil {
		return true, nil
	}
	return nil, nil
}

func (s scope) ret(r *ast.Return) (any, error) {
	if r.View != nil && s.checking {
		r.HTML = s.views[r.View.Text]
		if r.HTML == nil {
			return nil, problem("E053", r.View.Offset, r.View.Text)
		}
	}
	v, err := s.eval(r.Value, 0)
	if err != nil {
		return nil, err
	}
	if r.Status == 0 {
		if s.checking {
			return true, nil
		}
		return v, nil
	}
	if record, ok := v.(value.Record); ok {
		v = record.Fields
	}
	body, ok := v.(map[string]any)
	if !ok && v != nil {
		return nil, problem("E028", r.Value.Offset, "")
	}
	if !s.checking {
		for key, value := range body {
			s.budget -= len(key)
			if items, ok := value.([]any); ok {
				s.budget -= arrayCost(items)
			}
			if text, ok := value.(string); ok {
				s.budget -= len(text)
			}
			if s.budget < 0 {
				return nil, problem("E018", r.Value.Offset, "")
			}
		}
	}
	if r.HTML != nil {
		return s.page(r, body)
	}
	return Route{Status: r.Status, Body: body}, nil
}

func (s scope) call(e *ast.Expr, depth int) (any, error) {
	if e.Text == "ok" || e.Text == "err" {
		return s.construct(e, depth)
	}
	if builtin(e.Text) {
		return s.builtinCall(e, depth)
	}
	if _, ok := s.types[e.Text]; ok {
		return s.record(e, depth)
	}
	fn, ok := s.functions[e.Text]
	if !ok {
		return nil, problem("E021", e.Offset, e.Text)
	}
	if len(fn.Params) != len(e.Args) {
		return nil, problem("E022", e.Offset, e.Text)
	}
	if s.calls >= 128 {
		return nil, problem("E018", e.Offset, "")
	}
	frame := s.frame(s.checking)
	frame.calls = s.calls + 1
	for i, arg := range e.Args {
		v, err := s.eval(arg, depth+1)
		if err != nil {
			return nil, err
		}
		frame.local[fn.Params[i]] = binding{value: v}
	}
	// Function bodies are validated once, independently of their callers.
	if s.checking {
		return nil, nil
	}
	return frame.execute(fn.Body)
}
