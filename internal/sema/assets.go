package sema

import (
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
func loadAssets(dir string, declarations []ast.Static) ([]Mount, error) {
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
			if count == 0 || info.Size() > remaining {
				return problem("E050", decl.Offset, "")
			}
			file, err := os.Open(path)
			if err != nil {
				return fail(name)
			}
			defer file.Close()
			opened, err := file.Stat()
			if err != nil || !os.SameFile(opened, info) {
				return fail(name)
			}
			data, err := io.ReadAll(io.LimitReader(file, remaining+1))
			if err != nil {
				return fail(name)
			}
			remaining -= int64(len(data))
			if remaining < 0 {
				return problem("E050", decl.Offset, "")
			}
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
