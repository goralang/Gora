package modules

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/goralang/Gora/internal/diag"
)

func write(t *testing.T, dir, file, src string) string {
	t.Helper()
	name := filepath.Join(dir, file)
	if err := os.MkdirAll(filepath.Dir(name), 0755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(name, []byte(src), 0600); err != nil {
		t.Fatal(err)
	}
	return name
}

func requireCode(t *testing.T, entry, code string) {
	t.Helper()
	_, err := Load(entry)
	if err == nil && code == "" {
		return
	}
	if d, ok := err.(*diag.Error); !ok || d.Code != code {
		t.Fatalf("want %q, got %v", code, err)
	}
}

func TestPaths(t *testing.T) {
	dir := t.TempDir()
	check := func(path, code string) {
		t.Helper()
		name := write(t, dir, "main.gr", fmt.Sprintf(`import lib %q main()=>{}`, path))
		requireCode(t, name, code)
	}
	write(t, dir, "lib/中文.gr", "pub value()=>42")
	write(t, dir, "lib/unrelated.gr", "@")
	check("lib/中文.gr", "")
	check("Lib/中文.gr", "E078")
	check("lib/missing.gr", "E078")
	for _, path := range []string{"", "other", "/abs.gr", "../a.gr", "a/../../b.gr", "C:/x.gr", `lib\x.gr`, "lib//x.gr", "a\nb.gr", "std/text.gr"} {
		check(path, "E077")
	}
	if err := os.Mkdir(filepath.Join(dir, "folder.gr"), 0755); err != nil {
		t.Fatal(err)
	}
	check("folder.gr", "E078")
	if os.Symlink("lib", filepath.Join(dir, "link")) == nil {
		check("link/中文.gr", "E078")
	}
	if os.Symlink(filepath.Join("lib", "中文.gr"), filepath.Join(dir, "alias.gr")) == nil {
		check("alias.gr", "E078")
	}
}

func TestDepthAndCachedSubtree(t *testing.T) {
	root := t.TempDir()
	// Load the tail first. Reusing it must still count the entire path.
	entry := write(t, root, "main.gr", fmt.Sprintf(`import tail "f%d.gr" import start "f1.gr" main()=>{}`, maxDepth-1))
	for i := 1; i < maxDepth; i++ {
		write(t, root, fmt.Sprintf("f%d.gr", i), fmt.Sprintf(`import next "f%d.gr"`, i+1))
	}
	last := fmt.Sprintf("f%d.gr", maxDepth)
	write(t, root, last, "pub f()=>42")
	requireCode(t, entry, "")
	write(t, root, last, `import more "more.gr"`)
	write(t, root, "more.gr", "pub f()=>42")
	requireCode(t, entry, "E081")
	write(t, root, "main.gr", `import start "f1.gr" main()=>{}`)
	requireCode(t, entry, "E081")
}

func TestFileLimit(t *testing.T) {
	root := t.TempDir()
	var imports strings.Builder
	for i := 1; i <= maxFiles+1; i++ {
		fmt.Fprintf(&imports, "import f%d \"f%d.gr\"\n", i, i)
		write(t, root, fmt.Sprintf("f%d.gr", i), "pub f()=>1")
		if i == maxFiles {
			requireCode(t, write(t, root, "main.gr", imports.String()+"main()=>{}"), "")
		}
	}
	requireCode(t, write(t, root, "main.gr", imports.String()+"main()=>{}"), "E081")
}

func TestSourceBudget(t *testing.T) {
	root := t.TempDir()
	entry := write(t, root, "main.gr", `import a "a.gr" import b "b.gr" main()=>{}`)
	const lib = `import x "shared.gr"`
	write(t, root, "a.gr", lib)
	write(t, root, "b.gr", lib)
	shared := write(t, root, "shared.gr", "//"+strings.Repeat(" ", maxBytes-2*len(lib)-2))
	requireCode(t, entry, "")
	if err := os.Truncate(shared, int64(maxBytes-2*len(lib)+1)); err != nil {
		t.Fatal(err)
	}
	requireCode(t, entry, "E081")
}
