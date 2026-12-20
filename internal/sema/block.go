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
	next.namespace = s.namespace
	next.parent = &s
	next.route, next.worker = s.route, s.worker
	next.calls = s.calls
	next.returns = s.returns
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
			_, err = s.builtinCall(stmt.Effect, stmt.Effect.Text, 0)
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
	var v any
	var err error
	if s.returns != nil && r.Value.Text == "err" && r.Value.Args != nil {
		// Only the outer constructor in a typed return may carry a record.
		// Count the constructor just as eval counts other expression nodes.
		s.steps--
		if s.steps < 0 {
			return nil, problem("E018", r.Value.Offset, "")
		}
		v, err = s.construct(r.Value, 0, true)
	} else {
		v, err = s.eval(r.Value, 0)
	}
	if err != nil {
		return nil, err
	}
	if r.Status == 0 {
		if s.returns != nil {
			if err := s.checkResult(r.Value, v); err != nil {
				return nil, err
			}
		}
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
		if fields, n := value.NestedJSON(body); n != 0 {
			if n < 0 || n > s.budget {
				return nil, problem("E018", r.Value.Offset, "")
			}
			s.budget -= n
			return Route{Status: r.Status, Body: fields}, nil
		}
		for key, value := range body {
			s.budget -= len(key)
			if items, ok := value.([]any); ok {
				if err := s.chargeArray(items, r.Value.Offset); err != nil {
					return nil, err
				}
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
		return s.construct(e, depth, false)
	}
	target := s.namespace
	if e.Qualifier != "" {
		m := s.imports[e.Qualifier]
		if m == nil || s.lookup(e.Qualifier) != nil {
			return nil, problem("E082", e.QualifierOffset, e.Qualifier)
		}
		target = s.modules[m]
	}
	if typ := target.records[e.Text]; typ != nil {
		if e.Qualifier != "" && !typ.Public {
			return nil, problem("E085", e.Offset, e.Qualifier+"."+e.Text)
		}
		e.Target = target.module.ID
		return s.record(e, typ, depth)
	}
	if e.Fields != nil {
		if e.Qualifier != "" {
			return nil, problem("E085", e.Offset, e.Qualifier+"."+e.Text)
		}
		return nil, problem("E040", e.Offset, e.Text)
	}
	if op := target.module.Builtins[e.Text]; op != "" {
		return s.builtinCall(e, op, depth)
	}
	fn, ok := target.functions[e.Text]
	if e.Qualifier != "" && (!ok || !fn.Public) {
		return nil, problem("E083", e.Offset, e.Qualifier+"."+e.Text)
	}
	if !ok {
		if builtin(e.Text) {
			return s.builtinCall(e, e.Text, depth)
		}
		return nil, problem("E021", e.Offset, e.Text)
	}
	if len(fn.Params) != len(e.Args) {
		return nil, problem("E022", e.Offset, e.Text)
	}
	if s.calls >= 128 {
		return nil, problem("E018", e.Offset, "")
	}
	e.Target = target.module.ID
	frame := s.frame(s.checking)
	frame.namespace = target
	frame.returns = fn.Signature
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
		if fn.Signature != nil {
			return result{signature: fn.Signature}, nil
		}
		return nil, nil
	}
	return frame.execute(fn.Body)
}
