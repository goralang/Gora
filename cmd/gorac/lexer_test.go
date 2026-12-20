package main

import (
	"bytes"
	"fmt"
	"io/fs"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"unicode/utf8"

	"github.com/goralang/Gora/internal/diag"
	"github.com/goralang/Gora/internal/lexer"
)

// Compare with the compiler without exposing a Go scanner to the Gora program.
// The Go tokens omit whitespace/comments, so derive these from the gaps.
func tokenListing(t *testing.T, src string, tokens []lexer.Token) string {
	t.Helper()
	var out strings.Builder
	escape := strings.NewReplacer("\\", "\\\\", "\r", "\\r", "\n", "\\n", "\t", "\\t")
	pos, line, col := 0, 1, 1
	emit := func(kind, raw string) {
		fmt.Fprintf(&out, "%s %d %d %d %d |%s|\n", kind, pos, pos+len(raw), line, col, escape.Replace(raw))
		pos += len(raw)
		for _, ch := range raw {
			if ch == '\n' {
				line++
				col = 1
			} else {
				col++
			}
		}
	}
	for _, token := range tokens {
		for pos < token.Offset {
			gap := src[pos:token.Offset]
			if strings.HasPrefix(gap, "//") {
				comment, _, _ := strings.Cut(gap, "\n")
				emit("comment", comment)
			} else {
				n := len(gap) - len(strings.TrimLeft(gap, " \t\r\n"))
				if n == 0 {
					t.Fatalf("unexpected gap at %d: %q", pos, gap)
				}
				emit("space", gap[:n])
			}
		}
		raw := token.Text
		switch {
		case raw == "":
			emit("eof", raw)
		case raw[0] == '"':
			emit("string", raw)
		case '0' <= raw[0] && raw[0] <= '9':
			emit("number", raw)
		case strings.ContainsRune("_abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ", rune(raw[0])):
			emit("word", raw)
		default:
			emit("symbol", raw)
		}
	}
	return out.String()
}

func TestGoraLexer(t *testing.T) {
	root := filepath.Join("..", "..", "examples")
	dir := t.TempDir()
	exe := filepath.Join(dir, "tokens.exe")
	var log bytes.Buffer
	if run([]string{"build", filepath.Join(root, "gorafmt", "tokens.gr"), "-o", exe}, &log, &log) != 0 {
		t.Fatal(log.String())
	}
	input := filepath.Join(dir, "input.gr")
	check := func(t *testing.T, code int, stdout, stderr string, args ...string) {
		t.Helper()
		cmd := exec.Command(exe, args...)
		cmd.Dir = dir
		var out, errOut bytes.Buffer
		cmd.Stdout, cmd.Stderr = &out, &errOut
		err := cmd.Run()
		if cmd.ProcessState == nil || cmd.ProcessState.ExitCode() != code || errOut.String() != stderr {
			t.Fatalf("%v: %v stderr=%q want %q", args, err, errOut.String(), stderr)
		}
		if got := out.String(); got != stdout {
			i := 0
			for i < len(got) && i < len(stdout) && got[i] == stdout[i] {
				i++
			}
			t.Fatalf("%v: first difference at byte %d: %.120q, want %.120q", args, i, got[i:], stdout[i:])
		}
	}
	compare := func(t *testing.T, src string) {
		t.Helper()
		if err := os.WriteFile(input, []byte(src), 0600); err != nil {
			t.Fatal(err)
		}
		tokens, err := lexer.Scan(src)
		if err != nil {
			msg := lexerDiagnostic(src, err)
			check(t, 1, "", msg, "input.gr")
			check(t, 1, "", msg, "--restore", "input.gr")
			return
		}
		check(t, 0, tokenListing(t, src, tokens), "", "input.gr")
		check(t, 0, src, "", "--restore", "input.gr")
	}
	// Pin the trivia locations independently of both scanners.
	if err := os.WriteFile(input, []byte("// 中😀\r\nlet~ a=\"a // b\""), 0600); err != nil {
		t.Fatal(err)
	}
	check(t, 0, `comment 0 11 1 1 |// 中😀\r|
space 11 12 1 7 |\n|
word 12 15 2 1 |let|
symbol 15 16 2 4 |~|
space 16 17 2 5 | |
word 17 18 2 6 |a|
symbol 18 19 2 7 |=|
string 19 27 2 8 |"a // b"|
eof 27 27 2 16 ||
`, "", "input.gr")
	lexerInputs(t, root, compare)
	check(t, 2, "", "usage: tokens [--restore] INPUT\n")
	check(t, 2, "", "usage: tokens [--restore] INPUT\n", "--restore")
	check(t, 2, "", "usage: tokens [--restore] INPUT\n", "--unknown")
	check(t, 2, "", "usage: tokens [--restore] INPUT\n", "a.gr", "b.gr")
	check(t, 1, "", "missing.gr: expected a regular file\n", "missing.gr")
	if err := os.WriteFile(input, []byte{0xff}, 0600); err != nil {
		t.Fatal(err)
	}
	check(t, 1, "", "input.gr: invalid UTF-8\n", "input.gr")
	dense := strings.Repeat("+", 131072)
	if err := os.WriteFile(input, []byte(dense), 0600); err != nil {
		t.Fatal(err)
	}
	check(t, 0, dense, "", "--restore", "input.gr")
	if err := os.WriteFile(input, []byte(dense+"+"), 0600); err != nil {
		t.Fatal(err)
	}
	check(t, 1, "", "[E018] input.gr:1:131073 [131072, 131073)\n", "--restore", "input.gr")
}

// Both Gora tools must agree with the compiler on exactly the same inputs.
func lexerInputs(t *testing.T, root string, compare func(*testing.T, string)) {
	t.Helper()
	for i, src := range []string{
		"", " \r\n\t", "// 中文😀\r\n// tail", "\tA_1 0030foo \r\n  x// end",
		"app 80{GET \"/\"=>{ret 200{if:1,ret:2,none:3}}}",
		"{}[]:,()?.~=+-*/%<> .. <- => == != <= >= ... < - >=== / /",
		"===>!=>=..<=<-a<--1// x\r z\n//last",
		`"a//b" "\u4E2d\uD83D\uDE00" "\"\\\/\b\f\n\r\t" "é😀"`,
		`"\uD800" "\uDFFF" "\uFFFF"`, "// 雪😀\r\n\"中😀\" @!", "a\n  雪", "ab!", "!x", "!!=",
		"\"abc", "\"a\\", "\"abc\r\nx", "\"a\\\nb", "\"\\q", "\"\\q\" @", `"\u12"`, `"\u11gg"`,
		`"\u0\"x"`, `"\"" "unterminated`, "\"\t\"", "\"\x00\"", "\"\x1f\"",
	} {
		t.Run(fmt.Sprintf("sample-%d", i), func(t *testing.T) { compare(t, src) })
	}
	err := filepath.WalkDir(root, func(path string, d fs.DirEntry, err error) error {
		if err != nil || d.IsDir() || filepath.Ext(path) != ".gr" {
			return err
		}
		src, err := os.ReadFile(path)
		if err != nil {
			return err
		}
		t.Run(filepath.ToSlash(path), func(t *testing.T) { compare(t, string(src)) })
		return nil
	})
	if err != nil {
		t.Fatal(err)
	}
}

func lexerDiagnostic(src string, err error) string {
	d := err.(*diag.Error)
	width := len(d.Arg)
	if d.Code == "E002" {
		width = strings.IndexAny(src[d.Offset:], "\r\n")
		if width < 0 {
			width = len(src) - d.Offset
		}
	}
	return frontendDiagnostic(src, d, width)
}

func frontendDiagnostic(src string, d *diag.Error, width int) string {
	line := 1 + strings.Count(src[:d.Offset], "\n")
	col := 1 + utf8.RuneCountInString(src[strings.LastIndexByte(src[:d.Offset], '\n')+1:d.Offset])
	return fmt.Sprintf("[%s] input.gr:%d:%d [%d, %d)\n", d.Code, line, col, d.Offset, d.Offset+width)
}
