package main

import (
	"bytes"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestLLVMSelection(t *testing.T) {
	dir := t.TempDir()
	src := moduleFile(t, dir, "main.gr", `main()=>{let~ s=0 loop x in [1,2] {if x>1 {s=s+x}} print(s)}`)
	t.Setenv("PATH", dir)
	t.Setenv("CLANG", "missing-clang")
	invoke := func(code int, args ...string) string {
		t.Helper()
		var out, stderr bytes.Buffer
		if got := run(args, &out, &stderr); got != code || (code == 0 && stderr.Len() != 0) || (code != 0 && out.Len() != 0) {
			t.Fatalf("%v: exit %d, stdout %.100q stderr %.300q", args, got, out.String(), stderr.String())
		}
		if code == 0 {
			return out.String()
		}
		return stderr.String()
	}
	const flag = "--backend=llvm"
	if invoke(0, flag, "check", src) != "" {
		t.Fatal("check was not silent")
	}
	ll := invoke(0, flag, "emit", src)
	if ll != invoke(0, "emit", src, flag) || strings.Contains(ll, dir) || strings.Contains(ll, "package main") || strings.Contains(ll, "#include") {
		t.Fatal("expected standalone deterministic LLVM IR")
	}
	for _, op := range []string{"define i32 @main()", "phi i64", "call {i64,i1} @llvm.sadd.with.overflow.i64", "icmp sgt i64", "call i1 @truth"} {
		if !strings.Contains(ll, op) {
			t.Fatalf("missing %s", op)
		}
	}
	invoke(2, flag, "--backend=native", "emit", src)
	invoke(2, flag, "dev", src)
	invoke(2, flag, "ir", src)
	if msg := invoke(1, flag, "build", src, "-o", src); !strings.Contains(msg, "invalid output") {
		t.Fatal(msg)
	}
	dest := moduleFile(t, dir, "existing", "unchanged")
	if msg := invoke(1, flag, "build", src, "-o", dest); !strings.Contains(msg, "missing-clang") {
		t.Fatal(msg)
	}
	if b, err := os.ReadFile(dest); err != nil || string(b) != "unchanged" {
		t.Fatalf("damaged output: %s %v", b, err)
	}
	if matches, _ := filepath.Glob(filepath.Join(dir, ".gorac-llvm-*")); len(matches) != 0 {
		t.Fatal(matches)
	}
}

func TestLLVMCapabilityDiagnostics(t *testing.T) {
	dir := t.TempDir()
	src := moduleFile(t, dir, "entry.gr", `import lib "lib.gr" main()=>{}`)
	lib := moduleFile(t, dir, "lib.gr", "// 中文\r\npub f()=>{ if false {ret \"text\"} ret 1 }")
	t.Setenv("CLANG", "must-not-run")
	for lang, want := range map[string]string{"en": "LLVM backend", "zh": "LLVM 后端"} {
		for _, mode := range []string{"check", "emit", "build", "run"} {
			var out, stderr bytes.Buffer
			if run([]string{"--lang=" + lang, "--backend=llvm", mode, src}, &out, &stderr) != 1 || out.Len() != 0 ||
				!strings.HasPrefix(stderr.String(), "[E089] "+lib+":2:26  "+want) {
				t.Fatalf("%s: stdout %.100q stderr %.300q", mode, out.String(), stderr.String())
			}
		}
	}
	for _, test := range []struct{ source, code string }{
		{"// app\napp 80{GET \"/\"=>{ret 200 {}}}", "E089"},
		{`main()=>{print(args())}`, "E089"},
		{`main()=>{let~ a=[1] a[]=2}`, "E089"},
		{`f():result[int,string]=>ok(1) main()=>{}`, "E089"},
		{`main()=>{print(missing)}`, "E011"},
	} {
		path := moduleFile(t, dir, "probe.gr", test.source)
		var out, stderr bytes.Buffer
		if run([]string{"--backend=llvm", "emit", path}, &out, &stderr) != 1 || out.Len() != 0 || !strings.HasPrefix(stderr.String(), "["+test.code+"]") {
			t.Fatalf("%s: %.300q", test.source, stderr.String())
		}
	}
}
