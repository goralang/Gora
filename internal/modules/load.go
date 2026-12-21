// Package modules loads the local dependencies of a Gora entry file.
package modules

import (
	"crypto/sha256"
	"errors"
	"fmt"
	"hash"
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
	App    *ast.App
	files  []source
	Inputs Inputs
}

func (b *Build) IsInput(info os.FileInfo) bool {
	for _, f := range b.files {
		if f.info != nil && os.SameFile(info, f.info) {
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
	digest    hash.Hash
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
	return load(entry, string(data), info, nil)
}

// LoadSource builds from the entry bytes sampled by the development watcher.
func LoadSource(entry, text string) (*Build, error) {
	return load(entry, text, nil, sha256.New())
}

func load(entry, text string, info os.FileInfo, digest hash.Hash) (*Build, error) {
	b := &Build{files: []source{{path: entry, text: text, info: info}}}
	var err error
	b.App, err = parser.Parse(text)
	if err != nil || len(b.App.Imports) == 0 {
		return b, err
	}
	l := loader{Build: b, root: filepath.Dir(entry), loaded: make(map[string]dependency), remaining: maxBytes}
	if digest != nil {
		b.Inputs.root = l.root
		l.digest = digest
	}
	_, err = l.visit(filepath.Base(entry), &b.App.Module)
	if l.digest != nil {
		copy(b.Inputs.Loaded[:], l.digest.Sum(nil))
	}
	return b, err
}

// Each export selects a shared value operation. Qualified names only enter
// scope through the import, never through a local file or a search path.
var standardModules = map[string]map[string]string{
	"std/io": {"write_stdout": "std/io.write_stdout", "write_stderr": "std/io.write_stderr"},
	"std/data": {
		"kind": "std/data.kind", "encode": "std/data.encode",
		"decode_string": "std/data.decode_string", "render_html": "std/data.render_html",
	},
	"std/fs": {
		"read_local": "std/fs.read_local", "read_tree": "std/fs.read_tree",
		"read_lines": "std/fs.read_lines", "write_lines": "std/fs.write_lines",
	},
	"std/dict": {"new": "std/dict.new", "has": "std/dict.has", "keys": "std/dict.keys"},
	"std/text": {
		"byte_len": "byte_len", "rune_count": "std/text.rune_count",
		"split": "split", "byte_slice": "std/text.byte_slice",
	},
}

func (l *loader) register(rel string, lib *ast.Module, height int) dependency {
	lib.Path = rel
	lib.ID = len(l.App.Libraries) + 1
	l.App.Libraries = append(l.App.Libraries, lib)
	dep := dependency{lib, height}
	l.loaded[rel] = dep
	return dep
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
			code := "E077"
			if strings.HasPrefix(imp.Path, "std/") && !strings.HasSuffix(imp.Path, ".gr") {
				code = "E087"
			}
			return 0, &diag.Error{Code: code, Offset: imp.PathOffset, Arg: imp.Path}
		}
		if seen[rel] {
			return 0, &diag.Error{Code: "E080", Offset: imp.PathOffset, Arg: imp.Path}
		}
		seen[rel] = true
		dep, exists := l.loaded[rel]
		if exports := standardModules[rel]; exports != nil {
			if !exists {
				dep = l.register(rel, &ast.Module{Builtins: exports}, 0)
			}
			imp.Target = dep.module
			continue
		}
		if start := slices.Index(l.stack, rel); start >= 0 {
			chain := strings.Join(l.stack[start:], " -> ") + " -> " + rel
			return 0, &diag.Error{Code: "E079", Offset: imp.PathOffset, Arg: chain}
		}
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
			dep = l.register(rel, lib, h)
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
	if strings.HasPrefix(raw, "std/") {
		return raw, standardModules[raw] != nil
	}
	if !strings.HasSuffix(raw, ".gr") || path.IsAbs(raw) ||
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

// Inputs tracks attempted reads, including a missing file that prevented a
// build. Loaded fingerprints exactly the bytes passed to the parser.
type Inputs struct {
	root   string
	paths  []string
	Loaded [sha256.Size]byte
}

func (in Inputs) Current() (sum [sha256.Size]byte) {
	if in.root == "" {
		return sum
	}
	h := sha256.New()
	remaining := int64(maxBytes)
	for _, rel := range in.paths {
		if _, err := readLocal(in.root, rel, &remaining, nil, h); err != nil {
			break
		}
	}
	copy(sum[:], h.Sum(nil))
	return sum
}

var (
	unavailable = errors.New("unavailable module")
	oversized   = errors.New("module exceeds byte limit")
)

// Both compilation and polling use the same traversal and aggregate budget.
// Hash a failed attempt as well, so creating an empty file counts as a change.
func readLocal(root, rel string, remaining *int64, dst io.Writer, digest hash.Hash) (info os.FileInfo, err error) {
	if digest != nil {
		fmt.Fprintf(digest, "%q ", rel)
		defer func() { fmt.Fprintf(digest, " %v\n", err) }()
	}
	file := root
	parts := strings.Split(rel, "/")
	for i, part := range parts {
		dir := file
		file = filepath.Join(dir, part)
		info, err = os.Lstat(file)
		if err != nil || info.Mode()&os.ModeSymlink != 0 || (i < len(parts)-1 && !info.IsDir()) || !exactName(dir, part) {
			return nil, unavailable
		}
	}
	if !info.Mode().IsRegular() {
		return nil, unavailable
	}
	if digest != nil {
		fmt.Fprintf(digest, "%d %d ", info.Size(), info.ModTime().UnixNano())
	}
	if info.Size() > *remaining {
		return nil, oversized
	}
	f, err := os.Open(file)
	if err != nil {
		return nil, unavailable
	}
	defer f.Close()
	opened, err := f.Stat()
	if err != nil || !os.SameFile(info, opened) {
		return nil, unavailable
	}
	if digest != nil {
		if dst == nil {
			dst = digest
		} else {
			dst = io.MultiWriter(dst, digest)
		}
	}
	n, err := io.Copy(dst, io.LimitReader(f, *remaining+1))
	if err != nil {
		return nil, unavailable
	}
	*remaining -= n
	if *remaining < 0 {
		return nil, oversized
	}
	return info, nil
}

func (l *loader) read(rel string, imp *ast.Import) (*ast.Module, error) {
	if len(l.files)-1 >= maxFiles {
		return nil, limit(imp, fmt.Sprintf("%d files", maxFiles))
	}
	if l.digest != nil {
		l.Inputs.paths = append(l.Inputs.paths, rel)
	}
	var text strings.Builder
	info, err := readLocal(l.root, rel, &l.remaining, &text, l.digest)
	if err == oversized {
		return nil, limit(imp, fmt.Sprintf("%d MiB", maxBytes>>20))
	}
	if err != nil {
		return nil, &diag.Error{Code: "E078", Offset: imp.PathOffset, Arg: imp.Path}
	}
	prev := l.files[len(l.files)-1]
	src := source{filepath.Join(l.root, rel), text.String(), info, prev.base + len(prev.text) + 1}
	l.files = append(l.files, src)
	return parser.ParseLibrary(src.text, src.base)
}
