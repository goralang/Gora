package sema

import (
	"errors"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"strings"

	"github.com/goralang/Gora/internal/ast"
)

type Asset struct{ Name, Data string }
type Mount struct {
	Pattern string
	Files   []Asset
}

// Only the compiler reads files. Requests look up exact keys in a read-only
// table, so a deployment never needs the source tree or filesystem access.
func loadAssets(dir string, declarations []ast.Static, views []viewFile) ([]Mount, error) {
	var mounts []Mount
	remaining, count := int64(16<<20), 4096
	for _, decl := range declarations {
		mount := Mount{Pattern: decl.Pattern}
		root := dir
		fail := func(path string) error { return problem("E049", decl.Offset, path) }
		// WalkDir does not follow symlinks, but intermediate components of
		// the declared root must also be checked before starting the walk.
		for _, part := range strings.Split(decl.Directory, "/") {
			root = filepath.Join(root, part)
			info, err := os.Lstat(root)
			if err != nil || !info.IsDir() || info.Mode()&os.ModeSymlink != 0 {
				return nil, fail(decl.Directory)
			}
		}
		err := filepath.WalkDir(root, func(path string, d fs.DirEntry, err error) error {
			if err != nil {
				return fail(decl.Directory)
			}
			if path == root {
				return nil
			}
			if strings.HasPrefix(d.Name(), ".") {
				if d.IsDir() {
					return filepath.SkipDir
				}
				return nil
			}
			if d.IsDir() {
				return nil
			}
			rel, err := filepath.Rel(root, path)
			if err != nil {
				return fail(decl.Directory)
			}
			name := filepath.ToSlash(rel)
			if strings.Contains(name, `\`) || !fs.ValidPath(name) {
				return fail(name)
			}
			info, err := d.Info()
			if err != nil || !info.Mode().IsRegular() {
				return fail(name)
			}
			// Also reject hard links and filesystem aliases of a view.
			for _, view := range views {
				if os.SameFile(info, view.info) {
					return problem("E059", view.offset, view.path)
				}
			}
			if count == 0 {
				return problem("E050", decl.Offset, "")
			}
			data, err := readRegular(path, info, remaining)
			if err == errTooLarge {
				return problem("E050", decl.Offset, "")
			}
			if err != nil {
				return fail(name)
			}
			remaining -= int64(len(data))
			count--
			mount.Files = append(mount.Files, Asset{Name: name, Data: string(data)})
			return nil
		})
		if err != nil {
			return nil, err
		}
		mounts = append(mounts, mount)
	}
	return mounts, nil
}

var errTooLarge = errors.New("embedded file exceeds remaining budget")

// Bound the read even if the file grows after Lstat.
func readRegular(path string, info os.FileInfo, remaining int64) ([]byte, error) {
	if !info.Mode().IsRegular() {
		return nil, fs.ErrInvalid
	}
	if info.Size() > remaining {
		return nil, errTooLarge
	}
	file, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer file.Close()
	opened, err := file.Stat()
	if err != nil || !os.SameFile(opened, info) {
		return nil, fs.ErrInvalid
	}
	data, err := io.ReadAll(io.LimitReader(file, remaining+1))
	if int64(len(data)) > remaining {
		return nil, errTooLarge
	}
	return data, err
}
