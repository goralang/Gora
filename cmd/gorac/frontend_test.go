package main

import (
	"bytes"
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"

	"github.com/goralang/Gora/internal/lexer"
)

type frontendCheck func(t *testing.T, src string, code int, diagnostic string, args ...string) []byte

func buildFrontend(t *testing.T, work string) frontendCheck {
	t.Helper()
	root := filepath.Join("..", "..", "examples")
	exe := filepath.Join(work, "frontend.exe")
	var log bytes.Buffer
	if run([]string{"build", filepath.Join(root, "frontend.gr"), "-o", exe}, &log, &log) != 0 {
		t.Fatal(log.String())
	}
	const name = "input.gr"
	path := filepath.Join(work, name)
	return func(t *testing.T, src string, code int, diagnostic string, args ...string) []byte {
		t.Helper()
		if err := os.WriteFile(path, []byte(src), 0600); err != nil {
			t.Fatal(err)
		}
		cmd := exec.Command(exe, args...)
		cmd.Dir = work
		cmd.Env = append(os.Environ(), "PATH=")
		var out, stderr bytes.Buffer
		cmd.Stdout, cmd.Stderr = &out, &stderr
		err := cmd.Run()
		if cmd.ProcessState == nil || cmd.ProcessState.ExitCode() != code || stderr.String() != diagnostic {
			t.Fatalf("%q: %v, stderr %.200q, want exit %d and stderr %.200q", args, err, stderr.String(), code, diagnostic)
		}
		if code != 0 && out.Len() != 0 {
			t.Fatalf("%q: unexpected partial output %.100q", args, out.Bytes())
		}
		if data, err := os.ReadFile(path); err != nil || string(data) != src {
			t.Fatalf("%q changed input: %v", args, err)
		}
		return out.Bytes()
	}
}

func TestGoraFrontendTokens(t *testing.T) {
	root := filepath.Join("..", "..", "examples")
	const name = "input.gr"
	work := t.TempDir()
	check := buildFrontend(t, work)
	compare := func(t *testing.T, src string) {
		t.Helper()
		tokens, err := lexer.Scan(src)
		if err != nil {
			check(t, src, 1, lexerDiagnostic(src, err), "--tokens", name)
			return
		}
		data := check(t, src, 0, "", "--tokens", name)
		var pairs [][]any
		if err := json.Unmarshal(data, &pairs); err != nil {
			t.Fatalf("invalid token JSON %.100q: %v", data, err)
		}
		if len(pairs) != len(tokens) || bytes.Count(data, []byte("\n")) != 1 || !bytes.HasSuffix(data, []byte("\n")) {
			t.Fatalf("expected %d pairs on one LF-terminated line, got %d: %.100q", len(tokens), len(pairs), data)
		}
		for i, tok := range tokens {
			pair := pairs[i]
			if len(pair) != 2 || pair[0] != tok.Text || pair[1] != float64(tok.Offset) {
				t.Fatalf("token %d: got %v, want [%q, %d]", i, pair, tok.Text, tok.Offset)
			}
		}
	}
	lexerInputs(t, root, compare)
	compare(t, "// \x00\r\n\t\"e\u0301\u2028\u2029\" // 😀\r\n < - <- 01")
	compare(t, `import m "missing.gr" main()=>{let =1 @}`)
	compare(t, `import m "missing.gr" main()=>{let =1}`)

	// Pin the documented byte offsets and exact output independently of Go.
	const src = "// 中😀\r\nmain()=>{}"
	const want = `[["main",12],["(",16],[")",17],["=>",18],["{",20],["}",21],["",22]]` + "\n"
	for _, file := range []string{name, filepath.Join(work, name)} {
		if got := check(t, src, 0, "", "--tokens", file); string(got) != want {
			t.Fatalf("got %q, want %q", got, want)
		}
	}
	for _, args := range [][]string{
		nil, {"--tokens"}, {name}, {"--tokens", name, name}, {"--tokens", "a.txt"}, {"--tokens", "--bad.gr"}, {"--unknown", name},
		{"--ast"}, {"--library", name}, {"--tokens", "--library", name}, {"--ast", "--library"}, {"--ast", name, name}, {"--ast", "--library", name, name},
	} {
		check(t, src, 2, "usage: frontend (--tokens | --ast [--library]) FILE.gr\n", args...)
	}
	check(t, src, 1, "missing.gr: expected a regular file\n", "--tokens", "missing.gr")
	check(t, "\xff", 1, "input.gr: invalid UTF-8\n", "--tokens", name)
	// Trivia counts toward the scan limit even though it is not emitted.
	check(t, strings.Repeat("x ", 65536)+"x", 1, "[E018] input.gr:1:131073 [131072, 131073)\n", "--tokens", name)

	// Keep the literal at 8 MiB and vary the number of escaped bytes.
	literal := func(plain int) string {
		return `"` + strings.Repeat(`\\`, ((8<<20)-plain-2)/2) + strings.Repeat("x", plain) + `"`
	}
	// Exactly 16 MiB including both a preceding token and the final LF.
	got := check(t, "x"+literal(30), 0, "", "--tokens", name)
	if len(got) != 16<<20 || !bytes.HasPrefix(got, []byte(`[["x",0],["\"`)) ||
		!bytes.HasSuffix(got, []byte(`x\"",1],["",8388609]]`+"\n")) {
		t.Fatalf("incorrect output at the JSON size limit (%d bytes)", len(got))
	}
	// The first pair fits, but adding EOF would exceed the limit.
	check(t, literal(20), 1, "[E018] input.gr:1:8388609 [8388608, 8388608)\n", "--tokens", name)
}
