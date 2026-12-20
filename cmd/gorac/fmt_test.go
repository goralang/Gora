package main

import (
	"bytes"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestFormattingCLI(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "test.gr")
	bad := filepath.Join(dir, "bad.gr")
	original := "main()=>{print(1)}"
	for file, src := range map[string]string{path: original, bad: "main()=>{"} {
		if err := os.WriteFile(file, []byte(src), 0600); err != nil {
			t.Fatal(err)
		}
	}
	read := func(file string) string {
		b, err := os.ReadFile(file)
		if err != nil {
			t.Fatal(err)
		}
		return string(b)
	}
	var out, stderr bytes.Buffer
	check := func(code int, args ...string) {
		t.Helper()
		out.Reset()
		stderr.Reset()
		if got := run(args, &out, &stderr); got != code {
			t.Fatalf("%v: code %d, stderr %s", args, got, stderr.String())
		}
	}
	check(0, "fmt", path)
	want := out.String()
	if read(path) != original || want == original {
		t.Fatal("unexpected stdout or file contents")
	}
	check(1, "fmt", "--check", path)
	if out.String() != path+"\n" || read(path) != original {
		t.Fatal("check modified input or omitted path")
	}
	check(2, "fmt", "--check", "-w", path)
	check(0, "fmt", "-w", path)
	if read(path) != want {
		t.Fatal("write did not match stdout")
	}
	check(0, "fmt", "--check", path)
	check(1, "--lang=zh", "fmt", "-w", bad)
	if !strings.Contains(stderr.String(), "缺失对应的闭合符号") || read(bad) != "main()=>{" {
		t.Fatal(stderr.String())
	}
	check(2, "fmt")
	check(2, "fmt", path, bad)
	for _, arg := range []string{"version", "--version", "-v"} {
		check(0, arg)
		if !strings.HasPrefix(out.String(), "gorac "+strings.TrimSpace(target)+"-dev ") {
			t.Fatal(out.String())
		}
	}
}
