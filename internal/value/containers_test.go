package value

import (
	"reflect"
	"testing"
)

func TestArraySnapshotsAndGrowth(t *testing.T) {
	for _, n := range []int{1024, 2048, 4096} {
		xs := []any{}
		copied := 0
		for i := 0; i < n; i++ {
			out, cost, code := SetIndex(xs, AppendIndex{}, int64(i), false, 16<<20)
			if code != "" {
				t.Fatal(code)
			}
			next := out.([]any)
			moved := 0
			if i > 0 && &next[0] != &xs[0] {
				moved = i
			}
			copied += moved
			if cost != (moved+1)*arraySlot || len(next) != i+1 || next[i] != int64(i) {
				t.Fatalf("append %d, cost %d", i, cost)
			}
			xs = next
		}
		if copied >= 2*n {
			t.Fatalf("%d appends copied %d elements", n, copied)
		}
		t.Logf("%d appends copied %d elements", n, copied)
	}
}

func TestArrayForks(t *testing.T) {
	xs := make([]any, 1, 4)
	xs[0] = "a"
	saved := Snapshot(xs)
	left, _, code := SetIndex(xs, AppendIndex{}, "b", false, 17)
	if code != "" {
		t.Fatal(code)
	}
	right, _, code := SetIndex(saved, AppendIndex{}, "c", false, 33)
	if code != "" {
		t.Fatal(code)
	}
	replaced, _, code := SetIndex(left, int64(1), "d", false, 49)
	if code != "" || !reflect.DeepEqual(left, []any{"a", "b"}) || !reflect.DeepEqual(right, []any{"a", "c"}) || !reflect.DeepEqual(replaced, []any{"a", "d"}) || !reflect.DeepEqual(saved, []any{"a"}) {
		t.Fatal(left, right, replaced, saved, code)
	}
	if _, _, code := SetIndex(left, int64(1), "d", false, 48); code != "E018" {
		t.Fatal(code)
	}
	if _, _, code := SetIndex(left, int64(2), "d", false, 99); code != "E034" {
		t.Fatal(code)
	}
}

func TestNestedCost(t *testing.T) {
	var v any = int64(0)
	for i := 0; i < 64; i++ {
		v = []any{v}
	}
	if n, code := ArrayCost(v.([]any), 1024); code != "" || n != 1024 {
		t.Fatal(n, code)
	}
	if _, code := ArrayCost([]any{v}, 16<<20); code != "E018" {
		t.Fatal(code)
	}
	if _, _, code := SetIndex(&Dictionary{}, "deep", v, false, 16<<20); code != "E018" {
		t.Fatal(code)
	}
	leaf := []any{Record{Name: "X", Fields: map[string]any{"n": "a"}}}
	d, _, code := SetIndex(&Dictionary{}, "k", leaf, false, 1024)
	if code != "" {
		t.Fatal(code)
	}
	// Each occurrence includes the dictionary, record and array slots.
	total := 2 * (arraySlot + dictSlot + 1 + arraySlot + arraySlot + 2)
	if n, code := ArrayCost([]any{d, d}, total); code != "" || n != total {
		t.Fatal(n, code)
	}
	if _, code := ArrayCost([]any{d, d}, total-1); code != "E018" {
		t.Fatal(code)
	}
}
