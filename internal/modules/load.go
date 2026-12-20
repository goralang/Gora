// Package modules loads the local dependencies of a Gora entry file.
package modules

import (
	"fmt"
	"io"
	"os"
	"path"
	"path/filepath"
	"slices"
	"strings"
	"unicode"

	"github.com/goralang/Gora/internal/ast"
	"github.com/goralang/Gora/internal/diag"
	"github.com/goralang/Gora/internal/parser"
)

const (
	maxFiles = 128 // dependencies only
	maxDepth = 32  // import edges
	maxBytes = 8 << 20
)

type source struct {
	path, text string
	info       os.FileInfo
	base       int
}

// Build retains source ranges even when loading or parsing a library fails.
type Build struct {
	App   *ast.App
	files []source
}

func (b *Build) IsInput(info os.FileInfo) bool {
	for _, f := range b.files {
		if os.SameFile(info, f.info) {
			return true
		}
	}
	return false
}

// Diagnostic translates a build-wide position back to the original file.
// Each file has a distinct EOF position, including empty files.
func (b *Build) Diagnostic(d *diag.Error) (string, string, diag.Error) {
	i, _ := slices.BinarySearchFunc(b.files, d.Offset, func(f source, offset int) int {
		return f.base + len(f.text) - offset
	})
	f := b.files[i]
	local := *d
	local.Offset -= f.base
	return f.path, f.text, local
}

type dependency struct {
	module *ast.Module
	height int // longest path below this module, including cached descendants
}

type loader struct {
	*Build
	root      string
	stack     []string
	loaded    map[string]dependency
	remaining int64
}

// Load returns a partial build on source errors so callers can render diagnostics.
func Load(entry string) (*Build, error) {
	info, err := os.Stat(entry)
	if err != nil {
		return nil, err
	}
	data, err := os.ReadFile(entry)
	if err != nil {
		return nil, err
	}
	b := &Build{files: []source{{path: entry, text: string(data), info: info}}}
	b.App, err = parser.Parse(b.files[0].text)
	if err != nil || len(b.App.Imports) == 0 {
		return b, err
	}
	l := loader{Build: b, root: filepath.Dir(entry), loaded: make(map[string]dependency), remaining: maxBytes}
	_, err = l.visit(filepath.Base(entry), &b.App.Module)
	return b, err
}

func (l *loader) visit(name string, m *ast.Module) (int, error) {
	l.stack = append(l.stack, name)
	defer func() { l.stack = l.stack[:len(l.stack)-1] }()
	seen := map[string]bool{}
	aliases := map[string]bool{}
	height := 0
	for i := range m.Imports {
		imp := &m.Imports[i]
		if aliases[imp.Alias] {
			return 0, &diag.Error{Code: "E012", Offset: imp.Offset, Arg: imp.Alias}
		}
		aliases[imp.Alias] = true
		rel, ok := resolve(name, imp.Path)
		if !ok {
			return 0, &diag.Error{Code: "E077", Offset: imp.PathOffset, Arg: imp.Path}
		}
		if seen[rel] {
			return 0, &diag.Error{Code: "E080", Offset: imp.PathOffset, Arg: imp.Path}
		}
		seen[rel] = true
		if start := slices.Index(l.stack, rel); start >= 0 {
			chain := strings.Join(l.stack[start:], " -> ") + " -> " + rel
			return 0, &diag.Error{Code: "E079", Offset: imp.PathOffset, Arg: chain}
		}
		dep, exists := l.loaded[rel]
		if len(l.stack)+dep.height > maxDepth {
			return 0, limit(imp, fmt.Sprintf("%d levels", maxDepth))
		}
		if !exists {
			lib, err := l.read(rel, imp)
			if err != nil {
				return 0, err
			}
			h, err := l.visit(rel, lib)
			if err != nil {
				return 0, err
			}
			lib.ID = len(l.App.Libraries) + 1
			l.App.Libraries = append(l.App.Libraries, lib)
			dep = dependency{lib, h}
			l.loaded[rel] = dep
		}
		imp.Target = dep.module
		height = max(height, dep.height+1)
	}
	return height, nil
}

func limit(imp *ast.Import, what string) error {
	return &diag.Error{Code: "E081", Offset: imp.PathOffset, Arg: what}
}

func resolve(from, raw string) (string, bool) {
	if !strings.HasSuffix(raw, ".gr") || strings.HasPrefix(raw, "std/") || path.IsAbs(raw) ||
		strings.ContainsAny(raw, `\:`) || strings.IndexFunc(raw, unicode.IsControl) >= 0 {
		return "", false
	}
	for _, part := range strings.Split(raw, "/") {
		if part == "." || part == ".." {
			continue
		}
		if part == "" || strings.HasSuffix(part, ".") || strings.HasSuffix(part, " ") || !filepath.IsLocal(part) {
			return "", false
		}
	}
	rel := path.Join(path.Dir(from), raw)
	return rel, filepath.IsLocal(filepath.FromSlash(rel))
}

// Require exact spelling even on case-insensitive filesystems. Do not read
// unrelated files or follow symlinks along the dependency path.
func exactName(dir, name string) bool {
	f, err := os.Open(dir)
	if err != nil {
		return false
	}
	defer f.Close()
	for {
		batch, err := f.Readdirnames(128)
		if slices.Contains(batch, name) {
			return true
		}
		if err != nil {
			return false
		}
	}
}

func (l *loader) read(rel string, imp *ast.Import) (*ast.Module, error) {
	if len(l.files)-1 >= maxFiles {
		return nil, limit(imp, fmt.Sprintf("%d files", maxFiles))
	}
	fail := &diag.Error{Code: "E078", Offset: imp.PathOffset, Arg: imp.Path}
	file := l.root
	var info os.FileInfo
	var err error
	parts := strings.Split(rel, "/")
	for i, part := range parts {
		dir := file
		file = filepath.Join(dir, part)
		info, err = os.Lstat(file)
		if err != nil || info.Mode()&os.ModeSymlink != 0 || (i < len(parts)-1 && !info.IsDir()) || !exactName(dir, part) {
			return nil, fail
		}
	}
	if !info.Mode().IsRegular() {
		return nil, fail
	}
	if info.Size() > l.remaining {
		return nil, limit(imp, fmt.Sprintf("%d MiB", maxBytes>>20))
	}
	f, err := os.Open(file)
	if err != nil {
		return nil, fail
	}
	defer f.Close()
	data, err := io.ReadAll(io.LimitReader(f, l.remaining+1))
	if err != nil {
		return nil, fail
	}
	l.remaining -= int64(len(data))
	if l.remaining < 0 {
		return nil, limit(imp, fmt.Sprintf("%d MiB", maxBytes>>20))
	}
	prev := l.files[len(l.files)-1]
	src := source{file, string(data), info, prev.base + len(prev.text) + 1}
	l.files = append(l.files, src)
	return parser.ParseLibrary(src.text, src.base)
}
