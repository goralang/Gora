package sema

import (
	"encoding/json"
	"io/fs"
	"os"
	"path/filepath"
	"strings"
	"unicode"
	"unicode/utf8"

	"github.com/goralang/Gora/internal/ast"
)

type viewFile struct {
	path   string
	offset int
	info   os.FileInfo
}

type viewLoader struct {
	dir       string
	remaining int64
	byPath    map[string]*ast.Expr
	inputs    []viewFile
}

// IsViewFile prevents build -o from overwriting a template, including via aliases.
func (s *Service) IsViewFile(info os.FileInfo) bool {
	for _, input := range s.viewFiles {
		if os.SameFile(input.info, info) {
			return true
		}
	}
	return false
}

func (l *viewLoader) load(file *ast.Expr, mounts []ast.Static, p *program) (*ast.Expr, error) {
	name, err := stringLiteral(file)
	if err != nil {
		return nil, err
	}
	if cached := l.byPath[name]; cached != nil {
		return cached, nil
	}
	if !fs.ValidPath(name) || !filepath.IsLocal(name) || !strings.HasSuffix(name, ".html") ||
		strings.ContainsAny(name, `\:`) || strings.IndexFunc(name, unicode.IsControl) >= 0 {
		return nil, problem("E055", file.Offset, name)
	}
	for _, mount := range mounts {
		if strings.HasPrefix(name, mount.Directory+"/") {
			return nil, problem("E059", file.Offset, name)
		}
	}
	path := l.dir
	parts := strings.Split(name, "/")
	var info os.FileInfo
	for i, part := range parts {
		if strings.HasSuffix(part, ".") || strings.HasSuffix(part, " ") {
			return nil, problem("E055", file.Offset, name)
		}
		path = filepath.Join(path, part)
		info, err = os.Lstat(path)
		if err != nil || info.Mode()&os.ModeSymlink != 0 || (i < len(parts)-1 && !info.IsDir()) {
			return nil, problem("E056", file.Offset, name)
		}
	}
	data, err := readRegular(path, info, l.remaining)
	if err == errTooLarge {
		return nil, problem("E058", file.Offset, name)
	}
	if err != nil {
		return nil, problem("E056", file.Offset, name)
	}
	if !utf8.Valid(data) {
		return nil, problem("E057", file.Offset, name)
	}
	l.remaining -= int64(len(data))
	// Lower to the same string literal representation used by inline views.
	text := string(data)
	quoted, err := json.Marshal(text)
	if err != nil {
		return nil, err
	}
	literal := &ast.Expr{Text: string(quoted), Offset: file.Offset}
	if _, err := p.compilePage(literal, text, path); err != nil {
		return nil, err
	}
	l.byPath[name] = literal
	l.inputs = append(l.inputs, viewFile{name, file.Offset, info})
	return literal, nil
}
