package value

// BEGIN SHARED VALUES

const (
	arraySlot         = 16
	dictSlot          = 48 // key, value and ordered key slot
	MaxContainerDepth = 64
)

// AppendIndex cannot be produced by a source expression. In particular,
// nil is reserved for a key whose type is unknown during checking.
type AppendIndex struct{}

func IsElement(v any) bool {
	switch v.(type) {
	case []any, *Dictionary, Record:
		return true
	}
	return IsScalar(v)
}

// Measure the expanded value, counting every occurrence of shared children.
// Pass down the remaining budget so even a small DAG cannot cause an
// unbounded walk. Only newly stored items are measured on incremental writes.
func nestedCost(v any, depth, limit int) (int, string) {
	left := limit
	switch x := v.(type) {
	case int64, bool, None:
	case string:
		left -= len(x)
	case []any:
		if depth >= MaxContainerDepth || len(x) > left/arraySlot {
			return 0, "E018"
		}
		left -= len(x) * arraySlot
		for _, item := range x {
			n, code := nestedCost(item, depth+1, left)
			if code != "" {
				return 0, code
			}
			left -= n
		}
	case *Dictionary:
		if depth >= MaxContainerDepth || len(x.keys) > left/dictSlot {
			return 0, "E018"
		}
		left -= len(x.keys) * dictSlot
		for _, key := range x.keys {
			k := key.(string)
			left -= len(k)
			n, code := nestedCost(x.fields[k], depth+1, left)
			if code != "" {
				return 0, code
			}
			left -= n
		}
	case Record:
		if depth >= MaxContainerDepth || len(x.Fields) > left/arraySlot {
			return 0, "E018"
		}
		left -= len(x.Fields) * arraySlot
		for name, item := range x.Fields {
			left -= len(name)
			n, code := nestedCost(item, depth+1, left)
			if code != "" {
				return 0, code
			}
			left -= n
		}
	default:
		return 0, "E014"
	}
	if left < 0 {
		return 0, "E018"
	}
	return limit - left, ""
}

func ArrayCost(items []any, limit int) (int, string) {
	return nestedCost(items, 0, limit)
}

// Published prefixes never change. Replacing an element copies that prefix,
// while appending to an exclusive tail only copies on geometric growth.
func writeArray(xs []any, key, item any, checking bool, limit int) (any, int, string) {
	_, grow := key.(AppendIndex)
	i, integer := key.(int64)
	if !grow && !integer && !(checking && key == nil) {
		return nil, 0, "E014"
	}
	if checking {
		return xs, 0, ""
	}
	if !grow && (i < 0 || i >= int64(len(xs))) {
		return nil, 0, "E034"
	}
	n, code := nestedCost(item, 1, limit)
	if code != "" {
		return nil, 0, code
	}
	cost := n + arraySlot
	copyPrefix := !grow || len(xs) == cap(xs)
	if cost > limit || copyPrefix && len(xs) > (limit-cost)/arraySlot {
		return nil, 0, "E018"
	}
	if copyPrefix {
		cost += len(xs) * arraySlot
		capacity := len(xs)
		if grow {
			capacity = max(1, 2*len(xs))
		}
		next := make([]any, len(xs), capacity)
		copy(next, xs)
		xs = next
	}
	if grow {
		xs = append(xs, Snapshot(item))
	} else {
		xs[i] = Snapshot(item)
	}
	return xs, cost, ""
}

// FieldArray preserves flat unannotated record fields. Anonymous response
// fields can hold arrays of records or arrays, but never implicit dictionaries.
// Validation also sees type placeholders and shared graphs, so visit a given
// slice only once and avoid recursively following a long chain of bindings.
func FieldArray(items []any, record bool) bool {
	type span struct {
		start *any
		size  int
	}
	seen := map[span]bool{}
	stack := [][]any{items}
	for len(stack) > 0 {
		xs := stack[len(stack)-1]
		stack = stack[:len(stack)-1]
		for _, x := range xs {
			if IsScalar(x) {
				continue
			}
			if record {
				return false
			}
			switch child := x.(type) {
			case Record:
			case []any:
				if len(child) > 0 {
					id := span{&child[0], len(child)}
					if !seen[id] {
						seen[id] = true
						stack = append(stack, child)
					}
				}
			default:
				return false
			}
		}
	}
	return true
}
