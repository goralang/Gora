package main

import (
	"bytes"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
)

func TestLineOperations(t *testing.T) {
	dir := t.TempDir()
	moduleFile(t, dir, "std/fs", "@")
	moduleFile(t, dir, "helper.gr", `import f "std/fs"
pub read_lines(p)=>f.read_lines(p)`)
	marker := filepath.Join(dir, "marker")
	entry := moduleFile(t, dir, "main.gr", fmt.Sprintf(`import file "std/fs"
import helper "helper.gr"
read_lines()=>1
write_lines()=>2
let marker=file.write_lines(%q,["ran"])
save(path,lines)=>{
    file.write_lines(path,lines) ? {
        ok(done)=>{print(done==none) ret 0}
        err(reason)=>{print(reason) exit(1)}
    }
}
main()=>{
    let paths=args()
    if len(paths)>2 {ret save(paths[1],["first",read_lines(),write_lines()])}
    helper.read_lines(paths[0]) ? {
        ok(lines)=>{print(len(lines)) ret save(paths[1],lines)}
        err(reason)=>{print(reason) exit(1)}
    }
}`, marker))
	exe := filepath.Join(dir, "lines.exe")
	for _, args := range [][]string{{"check", entry}, {"emit", entry}, {"build", entry, "-o", exe}} {
		var out bytes.Buffer
		if run(args, &out, &out) != 0 {
			t.Fatal(out.String())
		}
		if _, err := os.Stat(marker); !os.IsNotExist(err) {
			t.Fatalf("%v performed file I/O", args)
		}
	}
	call := func(want int, msg string, args ...string) {
		t.Helper()
		cmd := exec.Command(exe, args...)
		cmd.Dir = dir
		out, err := cmd.CombinedOutput()
		if cmd.ProcessState == nil || cmd.ProcessState.ExitCode() != want || string(out) != msg {
			t.Fatalf("%v: %v, got %q, want %q", args, err, out, msg)
		}
		if temp, err := filepath.Glob(filepath.Join(dir, ".gora-*")); err != nil || len(temp) > 0 {
			t.Fatalf("temporary files %v: %v", temp, err)
		}
	}
	input, output := filepath.Join(dir, "in"), filepath.Join(dir, "out")
	for _, tc := range []struct {
		src, out string
		count    int
	}{
		{"", "", 0}, {"\n", "\n", 1}, {"a\n\n", "a\n\n", 2},
		{"中😀\r\n\n末行", "中😀\n\n末行\n", 3}, {"a\rb\r", "a\rb\r\n", 1},
		{strings.Repeat("\n", 65536), strings.Repeat("\n", 65536), 65536},
	} {
		if err := os.WriteFile(input, []byte(tc.src), 0600); err != nil {
			t.Fatal(err)
		}
		call(0, fmt.Sprintf("%d\ntrue\n", tc.count), "in", "out")
		if data, err := os.ReadFile(output); err != nil || string(data) != tc.out {
			t.Fatalf("output size %d: %v", len(data), err)
		}
	}
	if data, err := os.ReadFile(marker); err != nil || string(data) != "ran\n" {
		t.Fatal(err)
	}
	const limit = 16 << 20
	data := bytes.Repeat([]byte("x"), limit+1)
	data[limit-1] = '\n'
	if err := os.WriteFile(input, data[:limit], 0600); err != nil {
		t.Fatal(err)
	}
	call(0, "1\ntrue\n", "in", "out")
	if info, err := os.Stat(output); err != nil || info.Size() != limit {
		t.Fatalf("exact byte limit: %v %v", info, err)
	}
	data[limit-1] = 'x'
	if err := os.WriteFile(output, []byte("preserved"), 0600); err != nil {
		t.Fatal(err)
	}
	for _, tc := range []struct {
		src []byte
		msg string
	}{
		{data[:limit], "1\nfile too large\n"},
		{data, "file too large\n"},
		{bytes.Repeat([]byte("\n"), 65537), "too many lines\n"},
		{[]byte{0xff}, "invalid UTF-8\n"},
	} {
		if err := os.WriteFile(input, tc.src, 0600); err != nil {
			t.Fatal(err)
		}
		call(1, tc.msg, "in", "out")
	}
	call(1, "expected an array of strings\n", "in", "out", "invalid")
	call(1, "expected a regular file\n", ".", "out")
	if err := os.WriteFile(input, []byte("one"), 0600); err != nil {
		t.Fatal(err)
	}
	call(1, "1\nexpected a regular file\n", "in", ".")
	call(1, "1\ncannot create file\n", "in", "missing/out")
	if got, err := os.ReadFile(output); err != nil || string(got) != "preserved" {
		t.Fatal("failed write replaced output")
	}
}

func TestFSDiagnostics(t *testing.T) {
	for _, tc := range []struct{ src, code string }{
		{`main()=>{let r=f.read_lines()}`, "E022"},
		{`main()=>{let r=f.write_lines("x")}`, "E022"},
		{`main()=>{let r=f.read_lines(1)}`, "E014"},
		{`main()=>{let r=f.write_lines("x","text")}`, "E014"},
		{`main()=>{let r=f.write_lines(false,[])}`, "E014"},
		{`main()=>{let r=read_lines("x")}`, "E021"},
		{`main()=>{f.read_lines("x") ? {ok(xs)=>{print(xs+1)} err(e)=>{}}}`, "E014"},
		{`bad():result[string,string]=>f.read_lines("x") main()=>{}`, "E075"},
		{`type array {x} bad():result[array,string]=>f.read_lines("x") main()=>{}`, "E075"},
		{`bad():result[int,string]=>f.write_lines("x",[]) main()=>{}`, "E075"},
		{`app 80 {GET "/" => {let v=f.read_lines("x") ret 200 {}}}`, "E044"},
		{`app 80 {GET "/" => {let v=f.write_lines("x",[]) ret 200 {}}}`, "E044"},
	} {
		entry := moduleFile(t, t.TempDir(), "main.gr", `import f "std/fs" `+tc.src)
		var out bytes.Buffer
		if run([]string{"check", entry}, &out, &out) != 1 || !strings.HasPrefix(out.String(), "["+tc.code+"]") {
			t.Errorf("%s: expected %s, got %s", tc.src, tc.code, out.String())
		}
	}
	for _, call := range []string{`files.read_lines("x")`, `files.write_lines("x",[])`} {
		dir := t.TempDir()
		lib := moduleFile(t, dir, "lib.gr", `import files "std/fs"
pub access()=>`+call)
		entry := moduleFile(t, dir, "main.gr", `import helper "lib.gr" app 80 {GET "/" => {let x=helper.access() ret 200 {}}}`)
		var out bytes.Buffer
		if run([]string{"check", entry}, &out, &out) != 1 || !strings.Contains(out.String(), "[E044] "+lib+":2:") {
			t.Fatal(out.String())
		}
	}
}
