package sema

import (
	"os"
	"path/filepath"
	"testing"

	"github.com/goralang/Gora/internal/diag"
	"github.com/goralang/Gora/internal/parser"
)

func staticService(t *testing.T, dir, root, code string) *Service {
	t.Helper()
	tree, err := parser.Parse(`app 80 {static "/files" => "` + root + `"}`)
	if err != nil {
		t.Fatal(err)
	}
	service, err := CheckDir(tree, dir)
	if err == nil && code == "" {
		return service
	}
	if d, ok := err.(*diag.Error); !ok || d.Code != code {
		t.Fatalf("%s: got %v, want %s", root, err, code)
	}
	return nil
}

func TestStaticDirectory(t *testing.T) {
	dir := t.TempDir()
	staticService(t, dir, "web", "E049")
	if err := os.MkdirAll(filepath.Join(dir, "web", "sub"), 0755); err != nil {
		t.Fatal(err)
	}
	data := []byte{0, 255, 1, 2}
	for _, name := range []string{"sub/image.png", ".env", "sub/.key"} {
		if err := os.WriteFile(filepath.Join(dir, "web", name), data, 0600); err != nil {
			t.Fatal(err)
		}
	}
	svc := staticService(t, dir, "web", "")
	files := svc.Statics[0].Files
	if len(files) != 1 || files[0].Name != "sub/image.png" || files[0].Data != string(data) {
		t.Fatalf("%+v", files)
	}
	if err := os.Truncate(filepath.Join(dir, "web", "sub", "image.png"), (16<<20)+1); err != nil {
		t.Fatal(err)
	}
	staticService(t, dir, "web", "E050")
}

func TestStaticSymlinks(t *testing.T) {
	dir := t.TempDir()
	outside := t.TempDir()
	if err := os.Mkdir(filepath.Join(dir, "web"), 0755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(outside, "secret"), []byte("private"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink(outside, filepath.Join(dir, "link")); err != nil {
		t.Skip(err)
	}
	staticService(t, dir, "link", "E049")
	if err := os.Mkdir(filepath.Join(outside, "sub"), 0755); err != nil {
		t.Fatal(err)
	}
	staticService(t, dir, "link/sub", "E049")
	for _, target := range []string{outside, filepath.Join(outside, "secret")} {
		link := filepath.Join(dir, "web", "escape")
		if err := os.Symlink(target, link); err != nil {
			t.Fatal(err)
		}
		staticService(t, dir, "web", "E049")
		if err := os.Remove(link); err != nil {
			t.Fatal(err)
		}
	}
}
