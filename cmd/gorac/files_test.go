package main

import (
	"bytes"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"testing"
)

func TestCopyTool(t *testing.T) {
	dir := t.TempDir()
	src := "../../examples/copy.gr"
	input, output := filepath.Join(dir, "in.txt"), filepath.Join(dir, "out.txt")
	if err := os.WriteFile(input, []byte("中文😀\n"), 0600); err != nil {
		t.Fatal(err)
	}
	var stdout, stderr bytes.Buffer
	call := func(want int, args ...string) {
		t.Helper()
		stdout.Reset()
		stderr.Reset()
		if got := run(args, &stdout, &stderr); got != want {
			t.Fatalf("%v: code %d want %d: %s %s", args, got, want, stdout.String(), stderr.String())
		}
	}
	call(0, "run", src, "--", input, output)
	got, err := os.ReadFile(output)
	if err != nil || string(got) != "中文😀\n" || stdout.String() != "copied 4 code points\n" {
		t.Fatalf("%s, %s, %v", got, stdout.String(), err)
	}
	call(2, "run", src, "--", "--help")
	exe := filepath.Join(dir, "copy")
	if runtime.GOOS == "windows" {
		exe += ".exe"
	}
	call(0, "build", src, "-o", exe)
	for _, paths := range [][]string{{output + ".missing", output}, {input, dir}} {
		cmd := exec.Command(exe, paths...)
		if err := cmd.Run(); err == nil || cmd.ProcessState.ExitCode() != 1 {
			t.Fatalf("expected failure: %v, %v", paths, err)
		}
	}
	if err := os.WriteFile(input, []byte{0xff}, 0600); err != nil {
		t.Fatal(err)
	}
	if err := exec.Command(exe, input, output).Run(); err == nil {
		t.Fatal("invalid UTF-8 accepted")
	}
	if data, err := os.ReadFile(output); err != nil || string(data) != "中文😀\n" {
		t.Fatal("failed copy changed output")
	}
}

func TestNoCompilerIO(t *testing.T) {
	dir := t.TempDir()
	src := filepath.Join(dir, "main.gr")
	exe := filepath.Join(dir, "main")
	if runtime.GOOS == "windows" {
		exe += ".exe"
	}
	marker := filepath.Join(dir, "marker.txt")
	source := fmt.Sprintf(`let result=write_file(%q,"started")
 main()=>{result ? {ok(x)=>{print(x==none)} err(e)=>{exit(1)}}}`, marker)
	if err := os.WriteFile(src, []byte(source), 0600); err != nil {
		t.Fatal(err)
	}
	for _, args := range [][]string{{"check", src}, {"emit", src}, {"build", src, "-o", exe}} {
		var stdout, stderr bytes.Buffer
		if run(args, &stdout, &stderr) != 0 {
			t.Fatal(stderr.String())
		}
		if _, err := os.Stat(marker); !os.IsNotExist(err) {
			t.Fatalf("%v performed file I/O", args)
		}
	}
	if out, err := exec.Command(exe).CombinedOutput(); err != nil || string(out) != "true\n" {
		t.Fatalf("%s %v", out, err)
	}
	if data, err := os.ReadFile(marker); err != nil || string(data) != "started" {
		t.Fatal(string(data), err)
	}
}
