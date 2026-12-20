package main

import (
	"bytes"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"testing"

	"github.com/goralang/Gora/internal/diag"
	"github.com/goralang/Gora/internal/lexer"
)

func TestPositionExample(t *testing.T) {
	dir := t.TempDir()
	var programs []string
	for _, entry := range []string{"positions.gr", "positions/main.gr"} {
		exe := filepath.Join(dir, fmt.Sprintf("positions%d", len(programs)))
		if runtime.GOOS == "windows" {
			exe += ".exe"
		}
		var stderr bytes.Buffer
		if run([]string{"build", filepath.Join("../../examples", entry), "-o", exe}, &stderr, &stderr) != 0 {
			t.Fatal(stderr.String())
		}
		programs = append(programs, exe)
	}
	path := filepath.Join(dir, "input.txt")
	check := func(t *testing.T, src string, code int, want string) {
		t.Helper()
		if err := os.WriteFile(path, []byte(src), 0600); err != nil {
			t.Fatal(err)
		}
		for _, exe := range programs {
			cmd := exec.Command(exe, path)
			cmd.Dir = dir
			var stdout, stderr bytes.Buffer
			cmd.Stdout, cmd.Stderr = &stdout, &stderr
			err := cmd.Run()
			if cmd.ProcessState == nil || cmd.ProcessState.ExitCode() != code || stdout.String() != want+"\n" || stderr.Len() != 0 {
				t.Fatalf("%s: %v, stdout %.200q, stderr %.200q, want exit %d and %q", exe, err, stdout.String(), stderr.String(), code, want)
			}
		}
	}

	// Freeze the expected positions as well as comparing the two implementations.
	for _, tc := range []struct {
		src, word            string
		start, end, row, col int
	}{
		{"abc", "abc", 0, 3, 1, 1},
		{"// 中😀\nabc", "abc", 11, 14, 2, 1},
		{"// 中😀\n  @", "@", 13, 14, 2, 3},
		{"😀", "😀", 0, 4, 1, 1},
		{"// 中😀\n", "", 11, 11, 2, 1},
		{"// 中😀", "", 10, 10, 1, 6},
		{"", "", 0, 0, 1, 1},
		{" \t\r\n\t  ", "", 7, 7, 2, 4},
		{"//一\r\n\t//😀\r\n\t_ab9+5", "_ab9", 17, 21, 3, 2},
		{"  abc//尾部", "abc", 2, 5, 1, 3},
		{"//e\u0301", "", 5, 5, 1, 5},
		{" \t中", "中", 2, 5, 1, 3},
	} {
		t.Run(fmt.Sprintf("%q", tc.src), func(t *testing.T) {
			tokens, err := lexer.Scan(tc.src)
			var raw string
			var offset int
			var prefix string
			code := 0
			if err != nil {
				d, ok := err.(*diag.Error)
				if !ok || d.Code != "E001" {
					t.Fatal(err)
				}
				raw, offset = d.Arg, d.Offset
				prefix, code = "unexpected "+raw, 1
			} else {
				raw, offset = tokens[0].Text, tokens[0].Offset
				prefix = "word " + raw
				if raw == "" {
					prefix, code = "eof", 1
				}
			}
			if raw != tc.word || offset != tc.start || offset+len(raw) != tc.end {
				t.Fatalf("lexer: %q at %d", raw, offset)
			}
			rendered := (&diag.Error{Code: "E001", Offset: offset, Arg: raw}).Render("probe.gr", tc.src, "zh")
			if !strings.HasPrefix(rendered, fmt.Sprintf("[E001] probe.gr:%d:%d ", tc.row, tc.col)) {
				t.Fatal(rendered)
			}
			check(t, tc.src, code, fmt.Sprintf("%s %d %d %d %d", prefix, tc.start, tc.end, tc.row, tc.col))
		})
	}
	for _, exe := range programs {
		cmd := exec.Command(exe)
		out, err := cmd.CombinedOutput()
		if cmd.ProcessState == nil || cmd.ProcessState.ExitCode() != 2 || string(out) != "usage: positions INPUT\n" {
			t.Fatalf("%s: %v, usage %.200q", exe, err, out)
		}
	}
	check(t, strings.Repeat(" ", 65535)+"x", 0, "word x 65535 65536 1 65536")
	check(t, strings.Repeat(" ", 65533)+"😀", 1, "input exceeds 65536 bytes")
}

func TestColumnAfterMultibyteString(t *testing.T) {
	const src = `"中😀"@`
	_, err := lexer.Scan(src)
	d, ok := err.(*diag.Error)
	if !ok || d.Offset != 9 || !strings.HasPrefix(d.Render("test.gr", src, "en"), "[E001] test.gr:1:5 ") {
		t.Fatalf("diagnostic: %#v", err)
	}
}

func TestByteLenCompatibility(t *testing.T) {
	file := filepath.Join(t.TempDir(), "names.gr")
	for _, tc := range []struct{ src, want string }{
		{`main()=>{let byte_len=3 print(byte_len,byte_len("😀"))}`, "3 4\n"},
		{`read(x)=>byte_len(x,2) byte_len(a,b)=>a+b main()=>{print(read(40))}`, "42\n"},
		{`type byte_len {n:int} main()=>{print(byte_len(7).n,byte_len{n:8}.n)}`, "7 8\n"},
	} {
		if err := os.WriteFile(file, []byte(tc.src), 0600); err != nil {
			t.Fatal(err)
		}
		var out, stderr bytes.Buffer
		if run([]string{"run", file}, &out, &stderr) != 0 || out.String() != tc.want {
			t.Errorf("%s: %q %s", tc.src, out.String(), stderr.String())
		}
	}
}
