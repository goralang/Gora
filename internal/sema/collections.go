package sema

import (
	"github.com/goralang/Gora/internal/ast"
	"github.com/goralang/Gora/internal/value"
)

type channel struct{}

func (s scope) chargeArray(items []any, offset int) error {
	n, code := value.ArrayCost(items, s.budget)
	if code != "" {
		return problem(code, offset, "[]")
	}
	s.budget -= n
	return nil
}

func (s scope) array(e *ast.Expr, depth int) (any, error) {
	items := make([]any, len(e.Elements))
	for i, elem := range e.Elements {
		v, err := s.eval(elem, depth+1)
		if err != nil {
			return nil, err
		}
		if !value.IsElement(v) {
			return nil, problem("E014", elem.Offset, "[]")
		}
		items[i] = value.Snapshot(v)
	}
	if !s.checking {
		if err := s.chargeArray(items, e.Offset); err != nil {
			return nil, err
		}
	}
	return items, nil
}

func (s scope) access(e *ast.Expr, depth int) (any, error) {
	var args [3]any
	for i, x := range []*ast.Expr{e.Left, e.Index, e.End} {
		if x == nil {
			continue
		}
		v, err := s.eval(x, depth+1)
		if err != nil {
			return nil, err
		}
		args[i] = v
	}
	// A computed empty string may just be the type placeholder for a
	// dynamic key. Preserve known keys, including the literal "".
	if s.checking && e.Index != nil && args[1] == "" && e.Index.Text != `""` {
		switch args[0].(type) {
		case value.Record, map[string]any:
			args[1] = nil
		}
	}
	result, code := value.Access(args[0], args[1], args[2], e.Slice, s.checking)
	if code != "" {
		return nil, problem(code, e.Offset, "[]")
	}
	return result, nil
}

func (s scope) loop(stmt ast.Statement) (any, error) {
	v, err := s.eval(stmt.Value, 0)
	if err != nil {
		return nil, err
	}
	items, isArray := v.([]any)
	_, isChannel := v.(channel)
	text, isText := v.(string)
	if !isArray && !isChannel && !isText && v != nil {
		return nil, problem("E033", stmt.Value.Offset, "")
	}
	if s.checking {
		// Check the body once, including for an empty iterable.
		items = []any{nil}
		if isText {
			items[0] = ""
			text = ""
		}
	}
	for len(items) > 0 || text != "" {
		var item any
		if text != "" {
			item, text = value.NextChar(text)
		} else {
			item, items = items[0], items[1:]
		}
		s.steps--
		if s.steps < 0 {
			return nil, problem("E018", stmt.Offset, "")
		}
		child := s.child()
		child.local[stmt.Name] = binding{value: item}
		result, err := child.execute(*stmt.Loop)
		if err != nil {
			return nil, err
		}
		if result != nil && !s.checking {
			return result, nil
		}
	}
	return nil, nil
}

func (s scope) enableConcurrency(offset int) error {
	if s.route == nil {
		return problem("E036", offset, "")
	}
	s.route.Concurrent = true
	return nil
}

func (s scope) checkChannel(e *ast.Expr, depth int) error {
	if err := s.enableConcurrency(e.Offset); err != nil {
		return err
	}
	v, err := s.eval(e, depth)
	if err != nil {
		return err
	}
	if _, ok := v.(channel); !ok && v != nil {
		return problem("E035", e.Offset, "")
	}
	return nil
}

func (s scope) concurrent(stmt ast.Statement) error {
	if err := s.enableConcurrency(stmt.Offset); err != nil {
		return err
	}
	if stmt.Go != nil {
		if s.worker {
			return problem("E038", stmt.Offset, "")
		}
		child := s.child()
		child.worker = true
		_, err := child.execute(*stmt.Go)
		return err
	}
	if stmt.Close != nil {
		return s.checkChannel(stmt.Close, 0)
	}
	if err := s.checkChannel(stmt.Send, 0); err != nil {
		return err
	}
	_, err := s.eval(stmt.Value, 0)
	return err
}
