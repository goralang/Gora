package main

import (
	"bytes"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestExternalViewCLI(t *testing.T) {
	dir := t.TempDir()
	src := filepath.Join(dir, "main.gr")
	view := filepath.Join(dir, "hello.html")
	write := func(path, data string) {
		t.Helper()
		if err := os.WriteFile(path, []byte(data), 0600); err != nil {
			t.Fatal(err)
		}
	}
	write(src, `view title => file "hello.html"
app 1 {GET "/" => {ret 200 view title, {name:"Gora"}}}`)
	var out, stderr bytes.Buffer
	for _, command := range []string{"check", "emit", "build", "run"} {
		stderr.Reset()
		if run([]string{command, src}, &out, &stderr) != 1 || !strings.Contains(stderr.String(), "[E056] "+src+":1:20") || out.Len() != 0 {
			t.Fatalf("%s: %s", command, stderr.String())
		}
	}
	for _, tc := range []struct{ html, pos string }{
		{"{{.name}}\r\n中文😀{{ .other }}", "2:4"},
		{"标题\n<a href=\"{{.name}}", "2:19"},
	} {
		write(view, tc.html)
		for _, lang := range []string{"en", "zh"} {
			stderr.Reset()
			if run([]string{"--lang=" + lang, "check", src}, &out, &stderr) != 1 {
				t.Fatal("invalid template accepted")
			}
			label := "view declared at "
			if lang == "zh" {
				label = "视图声明于 "
			}
			if !strings.Contains(stderr.String(), "[E046] "+view+":"+tc.pos+" ") || !strings.Contains(stderr.String(), label+src+":1:20") {
				t.Fatal(stderr.String())
			}
		}
	}
	const text = "<p>{{.name}}</p>"
	write(view, text)
	stderr.Reset()
	if run([]string{"emit", src}, &out, &stderr) != 0 || !strings.Contains(out.String(), "<p>Gora</p>") || strings.Contains(out.String(), "hello.html") {
		t.Fatal(stderr.String())
	}
	if run([]string{"build", src, "-o", view}, &out, &stderr) != 1 || !strings.Contains(stderr.String(), "invalid output path") {
		t.Fatal("output can overwrite view", stderr.String())
	}
	if data, err := os.ReadFile(view); err != nil || string(data) != text {
		t.Fatal("view modified", err)
	}
}
