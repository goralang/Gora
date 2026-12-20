package main

import (
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"

	"github.com/goralang/Gora/internal/diag"
	"github.com/goralang/Gora/internal/formatter"
)

func runFmt(args []string, lang string, out, stderr io.Writer) int {
	mode := ""
	var paths []string
	for _, a := range args {
		switch {
		case a == "--lang=zh" || a == "--lang=en":
			lang = strings.TrimPrefix(a, "--lang=")
		case (a == "-w" || a == "--check") && mode == "":
			mode = a
		case !strings.HasPrefix(a, "-") && filepath.Ext(a) == ".gr":
			paths = append(paths, a)
		default:
			fmt.Fprintln(stderr, usage)
			return 2
		}
	}
	if len(paths) == 0 || mode == "" && len(paths) != 1 {
		fmt.Fprintln(stderr, usage)
		return 2
	}
	status := 0
	for _, path := range paths {
		data, err := os.ReadFile(path)
		if err != nil {
			fmt.Fprintln(stderr, err)
			status = 1
			continue
		}
		src := string(data)
		formatted, err := formatter.Source(src)
		if err != nil {
			if d, ok := err.(*diag.Error); ok {
				fmt.Fprintln(stderr, d.Render(path, src, lang))
			} else {
				fmt.Fprintln(stderr, path, err)
			}
			status = 1
			continue
		}
		switch {
		case mode == "":
			_, err = io.WriteString(out, formatted)
		case formatted == src:
			continue
		case mode == "--check":
			_, err = fmt.Fprintln(out, path)
			status = 1
		default:
			err = replaceSource(path, formatted)
		}
		if err != nil {
			fmt.Fprintln(stderr, err)
			status = 1
		}
	}
	return status
}

// Replace a regular file only after its formatted contents have been written.
func replaceSource(path, src string) error {
	info, err := os.Lstat(path)
	if err != nil {
		return err
	}
	if !info.Mode().IsRegular() {
		return fmt.Errorf("cannot replace non-regular file %q", path)
	}
	f, err := os.CreateTemp(filepath.Dir(path), ".gorac-fmt-*")
	if err != nil {
		return err
	}
	defer os.Remove(f.Name())
	_, err = f.WriteString(src)
	if err == nil {
		err = f.Chmod(info.Mode().Perm())
	}
	closeErr := f.Close()
	if err != nil {
		return err
	}
	if closeErr != nil {
		return closeErr
	}
	return os.Rename(f.Name(), path)
}
