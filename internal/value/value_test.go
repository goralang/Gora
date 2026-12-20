package value

import (
	"reflect"
	"testing"
)

func TestBuiltins(t *testing.T) {
	for _, tc := range []struct {
		name string
		args []any
		want any
	}{
		{"trim", []any{"\t中文 \n"}, "中文"},
		{"upper", []any{"góra"}, "GÓRA"},
		{"lower", []any{"GÓRA"}, "góra"},
		{"len", []any{"你😀a"}, int64(3)},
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
