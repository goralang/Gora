package main

import (
	"bytes"
	"encoding/json"
	"strings"
	"testing"

	"github.com/goralang/Gora/internal/ir"
)

func TestIRCommand(t *testing.T) {
	t.Setenv("PATH", t.TempDir())
	t.Setenv("CXX", "missing")
	invoke := func(want int, args ...string) string {
		t.Helper()
		var out, stderr bytes.Buffer
		if got := run(args, &out, &stderr); got != want || (want == 0 && stderr.Len() != 0) || (want != 0 && out.Len() != 0) {
			t.Fatalf("%v: exit %d stdout %.120q stderr %.240q", args, got, out.String(), stderr.String())
		}
		if want != 0 {
			return stderr.String()
		}
		return out.String()
	}
	source := `import x "lib.gr" main()=>{print(x.twice(21))}`
	compile := func() string {
		dir := t.TempDir()
		moduleFile(t, dir, "lib.gr", "pub twice(n)=>n+n")
		path := moduleFile(t, dir, "main.gr", source)
		invoke(2, "ir", path, "-o", "out")
		invoke(2, "--backend=native", "ir", path)
		invoke(2, "ir", path, "--backend=go")
		return invoke(0, "ir", path)
	}
	raw := compile()
	if raw != compile() {
		t.Fatal("IR depends on checkout path or iteration order")
	}
	for _, target := range []string{"package main", "fn_", "int64(", "std::", "c.binary(", "#include", "x.twice"} {
		if strings.Contains(raw, target) {
			t.Fatalf("IR contains %q", target)
		}
	}
	var p ir.Program
	if err := json.Unmarshal([]byte(raw), &p); err != nil {
		t.Fatal(err)
	}
	if err := p.Verify(); err != nil {
		t.Fatal(err)
	}
	if len(p.Modules) != 2 || p.Modules[0].Path != "lib.gr" {
		t.Fatal("missing dependency")
	}
	call := p.Modules[1].Functions[0].Body[0].Args[0][1]
	if call.Op != "call" || call.N != 1 || call.Text != "twice" || call.Module != p.Modules[0].ID || call.At != strings.Index(source, "twice") {
		t.Fatalf("call: %+v", call)
	}
	dir := t.TempDir()
	path := moduleFile(t, dir, "main.gr", source)
	moduleFile(t, dir, "lib.gr", "// 中\npub twice(n)=>n+missing")
	for _, lang := range []string{"--lang=en", "--lang=zh"} {
		got := invoke(1, lang, "ir", path)
		if got != invoke(1, lang, "check", path) || !strings.Contains(got, "E011") {
			t.Fatalf("diagnostic: %q", got)
		}
	}
}
