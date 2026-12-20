package sema

import "github.com/goralang/Gora/internal/ast"

type channel struct{}

func arrayCost(items []any) int {
	cost := len(items) * 16
	for _, v := range items {
		if str, ok := v.(string); ok {
			cost += len(str)
		}
	}
	return cost
}

func (s scope) array(e *ast.Expr, depth int) (any, error) {
	items := make([]any, len(e.Elements))
	for i, elem := range e.Elements {
		v, err := s.eval(elem, depth+1)
		if err != nil {
			return nil, err
		}
		if !scalar(v) {
			return nil, problem("E014", elem.Offset, "[]")
		}
		items[i] = v
	}
	if !s.checking {
		s.budget -= arrayCost(items)
		if s.budget < 0 {
			return nil, problem("E018", e.Offset, "")
		}
	}
	return items, nil
}

func (s scope) access(e *ast.Expr, depth int) (any, error) {
	base := e.Left
	if e.Index == nil {
		if len(e.Args) != 1 {
			return nil, problem("E022", e.Offset, "len")
		}
		base = e.Args[0]
	}
	v, err := s.eval(base, depth+1)
	if err != nil {
		return nil, err
	}
	items, ok := v.([]any)
	if !ok && v != nil {
		return nil, problem("E014", e.Offset, e.Text)
	}
	if e.Index == nil {
		return int64(len(items)), nil
	}
	index, err := s.eval(e.Index, depth+1)
	if err != nil {
		return nil, err
	}
	n, ok := index.(int64)
	if !ok && index != nil {
		return nil, problem("E014", e.Offset, "[]")
	}
	if s.checking {
		return nil, nil
	}
	if n < 0 || n >= int64(len(items)) {
		return nil, problem("E034", e.Offset, "")
	}
	return items[n], nil
}

func (s scope) loop(stmt ast.Statement) (any, error) {
	v, err := s.eval(stmt.Value, 0)
	if err != nil {
		return nil, err
	}
	items, isArray := v.([]any)
	_, isChannel := v.(channel)
	if !isArray && !isChannel && v != nil {
		return nil, problem("E033", stmt.Value.Offset, "")
	}
	if s.checking {
		// Validate once even when the array is empty. A loop can run zero times.
		items = []any{nil}
	}
	for _, item := range items {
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
