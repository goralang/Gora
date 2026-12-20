package sema

import (
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/goralang/Gora/internal/diag"
	"github.com/goralang/Gora/internal/parser"
)

func checkViews(t *testing.T, dir, src, code string) *Service {
	t.Helper()
	tree, err := parser.Parse(src)
	if err != nil {
		t.Fatal(err)
	}
	s, err := CheckDir(tree, dir)
	if code == "" && err == nil {
		return s
	}
	d, ok := err.(*diag.Error)
	if !ok || d.Code != code || code == "" {
		t.Fatalf("%s: got %v, want %s", src, err, code)
	}
	return nil
}

func TestViewFilePaths(t *testing.T) {
	dir := t.TempDir()
	const service = ` app 1 {GET "/" => {ret 200 {}}}`
	check := func(name, code string) {
		t.Helper()
		checkViews(t, dir, `view unused => file "`+name+`"`+service, code)
	}
	for _, name := range []string{"", ".", "x.txt", "/x.html", "C:/x.html", `sub\\x.html`, `x\u0000.html`,
		"../x.html", "a/./x.html", "a//x.html", `a/\u002e./x.html`, "x.html/", "a. /x.html"} {
		check(name, "E055")
	}
	check("missing.html", "E056")
	if err := os.Mkdir(filepath.Join(dir, "dir.html"), 0755); err != nil {
		t.Fatal(err)
	}
	check("dir.html", "E056")
	if err := os.WriteFile(filepath.Join(dir, "bad.html"), []byte{0xff}, 0600); err != nil {
		t.Fatal(err)
	}
	check("bad.html", "E057")
	if err := os.Mkdir(filepath.Join(dir, "public"), 0755); err != nil {
		t.Fatal(err)
	}
	const mounted = ` app 1 {static "/static" => "public"}`
	checkViews(t, dir, `view x => file "public/x.html"`+mounted, "E059")
	name := filepath.Join(dir, "个人 页.html")
	if err := os.WriteFile(name, []byte("ok"), 0600); err != nil {
		t.Fatal(err)
	}
	check("个人 页.html", "")
	if err := os.Link(name, filepath.Join(dir, "public", "alias.txt")); err == nil {
		checkViews(t, dir, `view x => file "个人 页.html"`+mounted, "E059")
	}
	if err := os.Symlink(name, filepath.Join(dir, "link.html")); err != nil {
		t.Skip(err)
	}
	check("link.html", "E056")
	if err := os.Symlink(dir, filepath.Join(dir, "sub")); err != nil {
		t.Fatal(err)
	}
	check("sub/个人 页.html", "E056")
}

func TestViewFileBudget(t *testing.T) {
	dir := t.TempDir()
	for _, name := range []string{"a.html", "b.html"} {
		if err := os.WriteFile(filepath.Join(dir, name), []byte(strings.Repeat("x", 8<<20)), 0600); err != nil {
			t.Fatal(err)
		}
	}
	const src = `view a => file "a.html" view alias => file "a.html" view b => file "b.html"
	app 1 {GET "/" => {ret 200 {}}}`
	s := checkViews(t, dir, src, "")
	if len(s.viewFiles) != 2 {
		t.Fatal("alias counted twice")
	}
	if err := os.Truncate(filepath.Join(dir, "b.html"), (8<<20)+1); err != nil {
		t.Fatal(err)
	}
	checkViews(t, dir, src, "E058")
}

func TestViewFileReferences(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "page.html")
	const decl = `view a => file "page.html" view b => file "page.html" `
	const src = decl + `file() => "Gora"
	app 1 {
		GET "/" => {let file = file() ret 200 view a, {x:file}}
		GET "/a/:x" (r) => {ret 200 view a, {x:r.x}}
		GET "/b/:x" (r) => {ret 200 view b, {x:r.x}}
	}`
	for _, tag := range []string{"h1", "h2"} {
		if err := os.WriteFile(path, []byte("<"+tag+">{{.x}}</"+tag+">\r\n"), 0600); err != nil {
			t.Fatal(err)
		}
		s := checkViews(t, dir, src, "")
		if len(s.Pages) != 1 || *s.Routes[0].HTML != "<"+tag+">Gora</"+tag+">\r\n" {
			t.Fatalf("bad rendering or duplicate templates: %+v", s)
		}
	}
	for _, tc := range []struct{ args, code string }{
		{"", "E047"}, {", {x:1, extra:2}", "E047"}, {", {x:[1]}", "E014"}, {", {x:{k:1}}", "E014"},
	} {
		checkViews(t, dir, decl+`app 1 {GET "/" => {if true {ret 200 {}} ret 200 view b`+tc.args+`}}`, tc.code)
	}
}
