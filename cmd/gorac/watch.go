package main

import (
	"crypto/sha256"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"strings"

	"github.com/goralang/Gora/internal/ast"
	"github.com/goralang/Gora/internal/modules"
	"github.com/goralang/Gora/internal/sema"
)

// Discover inputs before checking them. An absent or malformed template must
// remain observable so fixing it alone can recover a failed build.
type devInputs struct {
	libraries   modules.Inputs
	entry       string
	views, dirs []string
}

func inputsFor(path string, tree *ast.App) devInputs {
	w := devInputs{entry: path}
	if tree == nil {
		return w
	}
	seen := make(map[string]bool)
	for _, decl := range tree.Views {
		if decl.File == nil {
			continue
		}
		if name, err := sema.ViewPath(decl.File); err == nil && !seen[name] {
			w.views = append(w.views, name)
			seen[name] = true
		}
	}
	for _, mount := range tree.Statics {
		if !seen[mount.Directory] {
			w.dirs = append(w.dirs, mount.Directory)
			seen[mount.Directory] = true
		}
	}
	return w
}

func readEntry(path string) (string, error) {
	info, err := os.Stat(path)
	if err != nil {
		return "", err
	}
	if !info.Mode().IsRegular() {
		return "", fmt.Errorf("expected a regular file: %s", path)
	}
	data, err := os.ReadFile(path)
	return string(data), err
}

type devState struct {
	libraries         [sha256.Size]byte
	source, readError string
	deps              [sha256.Size]byte
}

func (w devInputs) current() devState {
	return w.snapshot(readEntry(w.entry))
}

// Walk only explicitly mounted trees. Directory timestamps would turn edits
// to ignored dotfiles into spurious rebuilds. Include file content to catch
// in-place writes on filesystems with coarse timestamp resolution.
func (w devInputs) snapshot(source string, readErr error) devState {
	return w.withLibraries(source, readErr, w.libraries.Current())
}

func (w devInputs) withLibraries(source string, readErr error, libs [sha256.Size]byte) devState {
	state := devState{source: source, libraries: libs}
	if readErr != nil {
		state.readError = readErr.Error()
	}
	h := sha256.New()
	// A fresh save of the same entry can retry a failed start (e.g. busy port).
	if info, err := os.Stat(w.entry); err == nil {
		fmt.Fprintf(h, "%d ", info.ModTime().UnixNano())
	}
	dir := filepath.Dir(w.entry)
	// Each of templates and assets has its own 16 MiB compiler budget.
	remaining := int64(16 << 20)
	var buf []byte
	record := func(path string, info os.FileInfo, err error) {
		if err != nil {
			fmt.Fprintf(h, "%q error %v\n", path, err)
			return
		}
		fmt.Fprintf(h, "%q %d ", path, info.Mode())
		if !info.Mode().IsRegular() {
			return
		}
		fmt.Fprintf(h, "%d %d ", info.Size(), info.ModTime().UnixNano())
		if info.Size() > remaining {
			return
		}
		file, err := os.Open(path)
		if err != nil {
			fmt.Fprint(h, err)
			return
		}
		defer file.Close()
		opened, err := file.Stat()
		if err != nil || !os.SameFile(info, opened) {
			fmt.Fprint(h, "changed")
			return
		}
		if buf == nil {
			buf = make([]byte, 32<<10)
		}
		n, err := io.CopyBuffer(h, io.LimitReader(file, info.Size()), buf)
		remaining -= n
		if err != nil {
			fmt.Fprint(h, err)
		}
	}
	// Never traverse a symlink in a declared path, including a parent
	// directory. Remember the first failure and notice its replacement.
	root := func(name string, folder bool) string {
		path := dir
		parts := strings.Split(name, "/")
		for i, part := range parts {
			path = filepath.Join(path, part)
			info, err := os.Lstat(path)
			if err != nil {
				record(path, nil, err)
				return ""
			}
			if info.Mode()&os.ModeSymlink != 0 || ((i < len(parts)-1 || folder) && !info.IsDir()) {
				fmt.Fprintf(h, "%q blocked %d ", path, info.Mode())
				return ""
			}
			if i == len(parts)-1 {
				record(path, info, nil)
			}
		}
		return path
	}
	for _, name := range w.views {
		root(name, false)
	}
	remaining = 16 << 20
	for _, name := range w.dirs {
		path := root(name, true)
		if path == "" {
			continue
		}
		_ = filepath.WalkDir(path, func(p string, entry fs.DirEntry, err error) error {
			if err != nil {
				record(p, nil, err)
				return nil
			}
			if p == path {
				return nil
			}
			if strings.HasPrefix(entry.Name(), ".") {
				if entry.IsDir() {
					return filepath.SkipDir
				}
				return nil
			}
			info, err := entry.Info()
			record(p, info, err)
			return nil
		})
	}
	copy(state.deps[:], h.Sum(nil))
	return state
}
