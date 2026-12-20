package main

import (
	"bytes"
	"os"
	"os/exec"
	"path/filepath"
	"testing"
)

func TestSymbolsCLI(t *testing.T) {
	dir := t.TempDir()
	exe := filepath.Join(dir, "symbols.exe")
	var out bytes.Buffer
	if run([]string{"build", "../../examples/symbols/main.gr", "-o", exe}, &out, &out) != 0 {
		t.Fatal(out.String())
	}
	call := func(want int, msg string, args ...string) {
		t.Helper()
		cmd := exec.Command(exe, args...)
		cmd.Dir = dir
		data, err := cmd.CombinedOutput()
		if cmd.ProcessState == nil || cmd.ProcessState.ExitCode() != want || string(data) != msg {
			t.Fatalf("%v: %v, got %q, want %q", args, err, data, msg)
		}
	}
	call(2, "usage: symbols INPUT OUTPUT\n")
	call(1, "expected a regular file\n", "missing.gr", "index.txt")
	for _, tc := range []struct{ src, index, msg string }{
		{"", "", ""},
		{"  // 中文😀\r\n \t\n", "", ""},
		{"// comment\r\npub type Z_1{_id:ID2, a: Other}\r\n\ttype A {a: string}", "Z_1 _id a\nA a\n", ""},
		{"type A {a: int, A:bool}\ntype a { a: A }\n", "A a A\na a\n", ""},
		{"type A {x:int}\n  type A{x:bool}", "", "duplicate type A 2 8"},
		{"type A { x: int, x: int }", "", "duplicate field x 1 18"},
		{"// 中\r\n  type A { 中: int }", "", "expected field name 2 12"},
		{"type A { x", "", "expected : 1 11"},
		{"pub type", "", "expected type name 1 9"},
		{"type A {x: int} // extra", "", "expected end of line 1 17"},
		{"type A {x: int, }", "", "expected field name 1 17"},
		{"type X {id: int", "", "expected , or } 1 16"},
		{"type A{}", "", "expected field name 1 8"},
		{"type A {x:@}", "", "expected field type 1 11"},
		{"func() => 42", "", "expected type 1 1"},
		{"type A {x:int}\n\xff", "", "invalid UTF-8"},
	} {
		moduleFile(t, dir, "input.gr", tc.src)
		dest := moduleFile(t, dir, "index.txt", "old")
		want := tc.index
		if tc.msg == "" {
			call(0, "", "input.gr", "index.txt")
		} else {
			call(1, tc.msg+"\n", "input.gr", "index.txt")
			want = "old"
		}
		if data, err := os.ReadFile(dest); err != nil || string(data) != want {
			t.Errorf("%q: output %q, expected %q: %v", tc.src, data, want, err)
		}
	}
	moduleFile(t, dir, "input.gr", "type Good { id: int }")
	call(1, "expected a regular file\n", "input.gr", ".")
}
