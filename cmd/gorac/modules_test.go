package main

import (
	"bytes"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
)

func moduleFile(t *testing.T, root, name, src string) string {
	t.Helper()
	path := filepath.Join(root, name)
	if err := os.MkdirAll(filepath.Dir(path), 0755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, []byte(src), 0600); err != nil {
		t.Fatal(err)
	}
	return path
}

func TestModuleCLI(t *testing.T) {
	dir := t.TempDir()
	compiler := filepath.Join(dir, "gorac.exe")
	if out, err := exec.Command("go", "build", "-o", compiler, ".").CombinedOutput(); err != nil {
		t.Fatalf("%v: %s", err, out)
	}
	invoke := func(cwd string, args ...string) []byte {
		t.Helper()
		cmd := exec.Command(compiler, args...)
		cmd.Dir = cwd
		out, err := cmd.CombinedOutput()
		if err != nil {
			t.Fatalf("%v: %v: %s", args, err, out)
		}
		return out
	}
	write := func(root string) string {
		moduleFile(t, root, "lib/helper.gr", `pub twice(n) => n + n`)
		return moduleFile(t, root, "main.gr", `import helper "lib/helper.gr"
main() => { print(helper.twice(21)) }`)
	}
	root := filepath.Join(dir, "项目")
	entry := write(root)
	if out := invoke(root, "check", "main.gr"); len(out) != 0 {
		t.Fatalf("check: %s", out)
	}
	src := invoke(root, "emit", "main.gr")
	if !bytes.Contains(src, []byte("package main")) || !bytes.Equal(src, invoke(dir, "emit", entry)) ||
		!bytes.Equal(src, invoke(dir, "emit", write(filepath.Join(dir, "copy")))) {
		t.Fatal("emit depends on working directory or location")
	}
	if out := invoke(root, "run", "main.gr"); string(out) != "42\n" {
		t.Fatalf("run: %s", out)
	}
	exe := filepath.Join(dir, "tool.exe")
	invoke(dir, "build", entry, "-o", exe)
	if out, err := exec.Command(exe).CombinedOutput(); err != nil || string(out) != "42\n" {
		t.Fatalf("tool: %v: %s", err, out)
	}
}

func TestModuleInputs(t *testing.T) {
	root := t.TempDir()
	entry := moduleFile(t, root, "main.gr", `import h "lib/h.gr" main() => { print(h.answer()) }`)
	lib := moduleFile(t, root, "lib/h.gr", `pub answer() => 42`)
	paths := []string{lib}
	link := filepath.Join(root, "alias")
	if os.Link(lib, link) == nil {
		paths = append(paths, link)
	}
	for _, dest := range paths {
		var out bytes.Buffer
		if run([]string{"build", entry, "-o", dest}, &out, &out) != 1 || !strings.Contains(out.String(), "invalid output path") {
			t.Fatalf("output %s: %s", dest, out.String())
		}
	}
}

func TestModuleScopes(t *testing.T) {
	root := t.TempDir()
	moduleFile(t, root, "shared.gr", `pub value(n) => n + 1`)
	moduleFile(t, root, "lib/left.gr", `import x "../shared.gr"
helper(n) => x.value(n)
pub value(n) => {
    if n == 0 { ret 0 }
    ret helper(n)
}
pub size(s) => byte_len(s)
pub checked(n): result[int, string] => {
    if n < 0 { ret err("negative") }
    ret ok(helper(n))
}`)
	moduleFile(t, root, "right.gr", `import y "./shared.gr"
helper(n) => y.value(n) + 1
pub value(n) => helper(n)`)
	entry := moduleFile(t, root, "main.gr", `import l "lib/left.gr"
import r "right.gr"
byte_len(s) => 99
import(x) => x + 1
pub(x) => import(x)
helper(n) => n
field(l) => l.value
main() => {
    let import = 41
    loop n in [41, -1] {
        l.checked(n) ? {
            ok(v) => { print(v) }
            err(msg) => { print(msg) }
        }
    }
    print(l.value(20), r.value(20), helper(20), l.size("中😀"), byte_len("中😀"), pub(import), field({value: 3}))
}`)
	var out bytes.Buffer
	if run([]string{"run", entry}, &out, &out) != 0 || out.String() != "42\nnegative\n21 22 20 7 99 42 3\n" {
		t.Fatal(out.String())
	}
	out.Reset()
	if run([]string{"emit", entry}, &out, &out) != 0 || strings.Count(out.String(), "func (c *request) fn_1_value(") != 1 {
		t.Fatal("shared library must be emitted once")
	}
}

func TestModuleDiagnostics(t *testing.T) {
	const entry = `import lib "lib.gr"
main() => { print(lib.f(21)) }`
	const lib = `pub f(n) => n + n`
	for _, tc := range []struct{ name, entry, lib, code, where, detail string }{
		{"missing", entry, "", "E078", "main.gr:1:12", "lib.gr"},
		{"cycle", entry, `import root "main.gr"`, "E079", "lib.gr:1:13", "main.gr -> lib.gr -> main.gr"},
		{"self", entry, `import self "./lib.gr"`, "E079", "lib.gr:1:13", "lib.gr -> lib.gr"},
		{"repeat", `import a "lib.gr" import b "./lib.gr" main()=>{}`, lib, "E080", "main.gr:1:28", "./lib.gr"},
		{"alias", `import a "lib.gr" import a "x.gr" main()=>{}`, lib, "E012", "main.gr:1:26", "a"},
		{"conflict", `import a "lib.gr" a()=>1 main()=>{}`, lib, "E012", "main.gr:1:19", "a"},
		{"private", entry, `f(n) => n+n`, "E083", "main.gr:2:23", "lib.f"},
		{"arity", entry, `pub f() => 42`, "E022", "main.gr:2:23", "f"},
		{"unknown", strings.Replace(entry, "lib.f", "bad.f", 1), lib, "E082", "main.gr:2:19", "bad"},
		{"shadow", `import a "lib.gr" g(a)=>a.f(1) main()=>{}`, lib, "E082", "main.gr:1:25", "a"},
		{"global", `import a "lib.gr" let v=1 main()=>{}`, `pub f()=>v`, "E011", "lib.gr:1:10", "v"},
		{"fn", `import a "lib.gr" g()=>1 main()=>{}`, `pub f()=>g()`, "E021", "lib.gr:1:10", "g"},
		{"type", `import a "lib.gr" type T { x } main()=>{}`, `pub f()=>T(1)`, "E021", "lib.gr:1:10", "T"},
		{"library entry", entry, `main()=>{}`, "E076", "lib.gr:1:1", "main"},
		{"init", entry, `let v=1`, "E076", "lib.gr:1:1", "let"},
		{"app", entry, `app 80 {}`, "E076", "lib.gr:1:1", "app"},
		{"lexer", entry, `pub f(n) => "中😀" @`, "E001", "lib.gr:1:18", "@"},
		{"parser", entry, "// 中文\r\npub f(n) => (n", "E003", "lib.gr:2:15", ")"},
		{"sema", entry, "// 中文\npub f(n) => \"中😀\" + xyz", "E011", "lib.gr:2:20", "xyz"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			root := t.TempDir()
			path := moduleFile(t, root, "main.gr", tc.entry)
			if tc.lib != "" {
				moduleFile(t, root, "lib.gr", tc.lib)
			}
			for _, lang := range []string{"en", "zh"} {
				for _, mode := range []string{"check", "emit", "build", "run"} {
					var out, stderr bytes.Buffer
					rc := run([]string{"--lang=" + lang, mode, path}, &out, &stderr)
					want := "[" + tc.code + "] " + filepath.Join(root, tc.where) + " "
					if rc != 1 || out.Len() != 0 || !strings.HasPrefix(stderr.String(), want) || !strings.Contains(stderr.String(), tc.detail) {
						t.Fatalf("%s %s: want %s with %q, got %d %s", lang, mode, want, tc.detail, rc, stderr.String())
					}
				}
			}
		})
	}
}

func TestModuleFmt(t *testing.T) {
	root := t.TempDir()
	lib := moduleFile(t, root, "lib.gr", `import other "missing.gr" // retained
pub f(n)=>other.twice(n)`)
	var out bytes.Buffer
	if run([]string{"fmt", lib}, &out, &out) != 0 || out.String() != `import other "missing.gr" // retained
pub f(n) => other.twice(n)
` {
		t.Fatal(out.String())
	}
}
