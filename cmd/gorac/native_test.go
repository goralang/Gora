package main

import (
	"bytes"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
)

func TestNativeSelection(t *testing.T) {
	dir := t.TempDir()
	src := moduleFile(t, dir, "main.gr", `main()=>{print("中\u00007")}`)
	t.Setenv("PATH", dir)
	t.Setenv("CXX", "missing-cxx")
	call := func(want int, args ...string) string {
		t.Helper()
		var out, stderr bytes.Buffer
		if got := run(args, &out, &stderr); got != want || (want == 0 && stderr.Len() != 0) || (want != 0 && out.Len() != 0) {
			t.Fatalf("%v: exit %d, stdout %.100q stderr %.300q", args, got, out.String(), stderr.String())
		}
		if want != 0 {
			return stderr.String()
		}
		return out.String()
	}
	if a, b := call(0, "emit", src), call(0, "--backend=go", "emit", src); a != b || !strings.Contains(a, "package main") {
		t.Fatal("default backend changed")
	}
	const flag = "--backend=native"
	call(0, flag, "check", src)
	a := call(0, flag, "emit", src)
	if a != call(0, "emit", src, flag) || !strings.Contains(a, `\0007`) || strings.Contains(a, dir) || strings.Contains(a, "package main") {
		t.Fatal("expected standalone deterministic C++ with NUL escape")
	}
	call(2, "--backend=unknown", "build", src)
	call(2, "--backend=go", flag, "emit", src)
	call(2, flag, "dev", src)
	call(2, flag, "fmt", src)
	call(2, flag, "run", src, "-o", "file")
	if !strings.Contains(call(1, flag, "build", src, "-o", src), "invalid output") {
		t.Fatal("allowed source overwrite")
	}
	dest := moduleFile(t, dir, "old", "preserve")
	if runtime.GOOS == "linux" || runtime.GOOS == "darwin" {
		if msg := call(1, flag, "build", src, "-o", dest); !strings.Contains(msg, "missing-cxx") {
			t.Fatal(msg)
		}
		if got, err := os.ReadFile(dest); err != nil || string(got) != "preserve" {
			t.Fatalf("failed build replaced output: %v", err)
		}
		if paths, _ := filepath.Glob(filepath.Join(dir, ".gorac-native-*")); len(paths) > 0 {
			t.Fatal(paths)
		}
	}
}

func TestNativeModuleDiagnostics(t *testing.T) {
	dir := t.TempDir()
	src := moduleFile(t, dir, "main.gr", `import l "lib.gr" main()=>{}`)
	lib := moduleFile(t, dir, "lib.gr", "import f \"std/fs\"\n// 中文\r\npub load()=>f.read_local(\".\",missing)")
	for lang, msg := range map[string]string{"zh": "未定义的变量", "en": "undefined variable"} {
		for _, mode := range []string{"check", "emit", "build", "run"} {
			var out, stderr bytes.Buffer
			if run([]string{"--lang=" + lang, "--backend=native", mode, src}, &out, &stderr) != 1 || out.Len() != 0 ||
				!strings.HasPrefix(stderr.String(), "[E011] "+lib+":3:30  "+msg+` "missing"`) {
				t.Fatalf("%s: stdout %.80q, stderr %.300q", mode, out.String(), stderr.String())
			}
		}
	}
}

func TestNativeServiceEmission(t *testing.T) {
	dir := t.TempDir()
	t.Setenv("PATH", dir)
	for _, example := range []string{"main", "expressions", "functions", "results", "requests", "text", "site", "channels"} {
		src := filepath.Join("../../examples", example+".gr")
		var out, stderr bytes.Buffer
		for _, mode := range []string{"check", "emit"} {
			if run([]string{"--backend=native", mode, src}, &out, &stderr) != 0 || stderr.Len() != 0 {
				t.Fatalf("%s %s: %s", mode, example, stderr.String())
			}
			if mode == "check" && out.Len() != 0 {
				t.Fatal("check wrote code")
			}
		}
		if !strings.Contains(out.String(), "web::serve(8080,") || strings.Contains(out.String(), "package main") {
			t.Fatalf("%s: missing standalone server", example)
		}
	}
	for _, tc := range []struct{ program, code string }{
		{"app 0 { GET \"/\" => {ret 200 {}} }", "E006"},
		{"app 80 { GET \"/\" => {ret 200 {v: 1/0}} }", "E015"},
		{"app 80 { GET \"/:id\" (r) => {ret 200 {v: r.unknown}} }", "E032"},
		{"app 80 { GET \"/:id\" => {ret 200 {}} GET \"/:name\" => {ret 200 {}} }", "E031"},
	} {
		src := moduleFile(t, dir, tc.code+".gr", tc.program)
		var out, stderr bytes.Buffer
		if run([]string{"--backend=native", "emit", src}, &out, &stderr) != 1 || out.Len() != 0 || !strings.HasPrefix(stderr.String(), "["+tc.code+"]") {
			t.Fatalf("%s: %s", tc.code, stderr.String())
		}
	}
}
