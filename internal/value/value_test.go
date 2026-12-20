package value

import (
	"encoding/json"
	"reflect"
	"testing"
)

func TestPageFieldsAndBudget(t *testing.T) {
	flag := PageField{Name: "enabled", Boolean: true}
	list := PageField{Name: "items", Weight: 2}
	bits := PageField{Name: "flags", Weight: 3, Boolean: true}
	if !flag.Accepts(false) || flag.Accepts(int64(0)) || !list.Accepts([]any{"x", int64(1), None{}}) ||
		list.Accepts([]any{[]any{1}}) || !bits.Accepts([]any{true, false}) || bits.Accepts([]any{"false"}) {
		t.Fatal("incorrect template types")
	}
	values := map[string]any{"items": []any{true, false}, "flags": []any{true}}
	list.Weight = 499999
	bits.Weight = 2
	if !WithinPageBudget([]PageField{list, bits}, values) {
		t.Fatal("rejected exact budget")
	}
	bits.Weight++
	if WithinPageBudget([]PageField{list, bits}, values) {
		t.Fatal("accepted excess work")
	}
}

func TestDictionarySnapshots(t *testing.T) {
	d, code := Apply("std/dict.new", nil, false, 1024)
	if code != "" {
		t.Fatal(code)
	}
	d, cost, code := SetIndex(d, "中", "a", false, 52)
	if cost != 52 || code != "" {
		t.Fatalf("first insert: %d %s", cost, code)
	}
	keys, code := Apply("std/dict.keys", []any{d}, false, 1024)
	if code != "" {
		t.Fatal(code)
	}
	next, _, code := SetIndex(d, "", None{}, false, 48)
	if code != "" || next != d {
		t.Fatal("exclusive write did not reuse the dictionary")
	}
	saved := Snapshot(d)
	if _, _, code := SetIndex(d, "中", true, false, 146); code != "E018" {
		t.Fatal("copy cost was not counted")
	}
	out, cost, code := SetIndex(d, "中", true, false, 147)
	if code != "" || cost != 147 || saved == out {
		t.Fatalf("copy: %d %s", cost, code)
	}
	if v, code := Access(saved, "中", nil, false, false); v != "a" || code != "" {
		t.Fatalf("changed snapshot: %v %s", v, code)
	}
	all, code := Apply("std/dict.keys", []any{out}, false, 1024)
	if code != "" || !reflect.DeepEqual(keys, []any{"中"}) || !reflect.DeepEqual(all, []any{"中", ""}) {
		t.Fatalf("keys: %v -> %v (%s)", keys, all, code)
	}
	if got := out.(*Dictionary).String(); got != `{"中": true, "": null}` {
		t.Fatalf("unordered output: %s", got)
	}
	if _, code := Apply("std/dict.keys", []any{out}, false, 31); code != "E018" {
		t.Fatal("unbounded key list")
	}
}

func TestBuiltins(t *testing.T) {
	for _, tc := range []struct {
		name string
		args []any
		want any
	}{
		{"trim", []any{"\t中文 \n"}, "中文"},
		{"upper", []any{"góra"}, "GÓRA"},
		{"byte_len", []any{""}, int64(0)},
		{"byte_len", []any{"abc"}, int64(3)},
		{"byte_len", []any{"中😀"}, int64(7)},
		{"byte_len", []any{"e\u0301\x00"}, int64(4)},
		{"lower", []any{"GÓRA"}, "góra"},
		{"len", []any{"你😀a"}, int64(3)},
		{"std/text.rune_count", []any{"中😀e\u0301"}, int64(4)},
		{"contains", []any{"gora", "or"}, true},
		{"starts_with", []any{"你好", "你"}, true},
		{"ends_with", []any{"你好", "你"}, false},
		{"replace", []any{"a-a", "a", "好"}, "好-好"},
		{"split", []any{"你😀", ""}, []any{"你", "😀"}},
		{"is_alpha", []any{"中"}, true},
		{"is_digit", []any{"７"}, true},
		{"is_digit", []any{"12"}, false},
		{"is_alpha", []any{""}, false},
	} {
		got, code := Apply(tc.name, tc.args, false, 1024)
		if code != "" || !reflect.DeepEqual(got, tc.want) {
			t.Errorf("%s: got %v, %s", tc.name, got, code)
		}
	}
	if _, code := Apply("replace", []any{"123", "", "abcdef"}, false, 10); code != "E018" {
		t.Fatal(code)
	}
}

func FuzzTextSlice(f *testing.F) {
	f.Add("你好😀", int64(1), int64(3))
	f.Add("", int64(0), int64(0))
	f.Fuzz(func(t *testing.T, input string, i, j int64) {
		runes := []rune(input)
		got, code := Access(string(runes), i, j, true, false)
		if i < 0 || j < i || j > int64(len(runes)) {
			if code != "E034" {
				t.Fatalf("invalid bounds %d..%d accepted", i, j)
			}
		} else if code != "" || got != string(runes[i:j]) {
			t.Fatalf("unexpected slice %v, %s", got, code)
		}
	})
}

func TestNestedJSONSize(t *testing.T) {
	leaf := Record{Name: "Leaf", Fields: map[string]any{"a": "<&中😀", "b": []any{true, None{}, int64(-1)}}}
	root := map[string]any{"first": leaf, "second": leaf, "n": false}
	fields, n := NestedJSON(root)
	data, err := json.Marshal(fields)
	if err != nil || len(data) != n {
		t.Fatalf("expected %d bytes, got %s, %v", n, data, err)
	}
	field := fields["first"].(map[string]any)
	if !reflect.DeepEqual(field, leaf.Fields) {
		t.Fatal(field)
	}
	if _, ok := root["first"].(Record); !ok {
		t.Fatal("mutated source record")
	}
}

func TestByteSlice(t *testing.T) {
	const op = "std/text.byte_slice"
	const s = "中😀e\u0301"
	for _, tc := range []struct {
		start, end int64
		want       string
	}{
		{0, 0, ""}, {0, 3, "中"}, {3, 7, "😀"}, {7, 10, "e\u0301"}, {8, 10, "\u0301"}, {10, 10, ""}, {0, 10, s},
	} {
		got, code := Apply(op, []any{s, tc.start, tc.end}, false, 1024)
		if code != "" || got != tc.want {
			t.Errorf("[%d,%d): %q %s", tc.start, tc.end, got, code)
		}
	}
	for _, pair := range [][2]int64{{-1, 0}, {0, -1}, {3, 2}, {3, 1 << 62}, {1, 3}, {3, 5}, {4, 4}, {8, 9}, {11, 11}} {
		if _, code := Apply(op, []any{s, pair[0], pair[1]}, false, 1024); code != "E034" {
			t.Errorf("invalid range %v gave %s", pair, code)
		}
	}
	if v, code := Apply(op, []any{nil, nil, int64(7)}, true, 0); code != "" || v != "" {
		t.Fatalf("dynamic validation: %v %s", v, code)
	}
}
