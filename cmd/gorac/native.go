package main

import (
	"context"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
)

func buildNative(ctx context.Context, dir, dest string, code []byte, out, stderr io.Writer) error {
	return link(ctx, dir, dest, code, out, stderr, "native", "main.cpp", os.Getenv("CXX"))
}

func buildLLVM(ctx context.Context, dir, dest string, code []byte, out, stderr io.Writer) error {
	driver := os.Getenv("CLANG")
	if driver == "" {
		driver = "clang"
	}
	return link(ctx, dir, dest, code, out, stderr, "llvm", "main.ll", driver)
}

// Link in a private directory on the destination filesystem. A failing linker
// must not truncate the previous executable or follow an output symlink.
func link(ctx context.Context, dir, dest string, code []byte, out, stderr io.Writer, backend, source, driver string) error {
	if runtime.GOOS != "linux" && runtime.GOOS != "darwin" && runtime.GOOS != "windows" {
		return fmt.Errorf("%s build requires Linux, macOS or Windows", backend)
	}
	if info, err := os.Lstat(dest); err == nil && !info.Mode().IsRegular() {
		return fmt.Errorf("invalid output path %q", dest)
	}
	if err := os.WriteFile(filepath.Join(dir, source), code, 0600); err != nil {
		return err
	}
	stage, err := os.MkdirTemp(filepath.Dir(dest), ".gorac-"+backend+"-*")
	if err != nil {
		return err
	}
	defer os.RemoveAll(stage)
	binary := filepath.Join(stage, "program")
	if driver == "" {
		driver = "c++"
		if runtime.GOOS == "windows" {
			driver = "cl"
		}
	} else if filepath.Base(driver) != driver {
		driver, err = filepath.Abs(driver)
		if err != nil {
			return err
		}
	}
	if runtime.GOOS == "windows" {
		binary += ".exe"
	}
	flags := []string{"-std=c++17", "-O1", "-pthread", source, "-o", binary}
	if backend == "llvm" {
		flags = []string{"-O1", "-Wno-override-module", source, "-o", binary}
		if runtime.GOOS == "windows" {
			arch := map[string]string{"amd64": "x86_64", "arm64": "aarch64"}[runtime.GOARCH]
			flags = append(flags, "--target="+arch+"-pc-windows-msvc", "-Wl,/STACK:16777216")
		}
	} else if runtime.GOOS == "windows" {
		flags = []string{"/nologo", "/std:c++17", "/utf-8", "/EHsc", "/bigobj", "/O1", "main.cpp", "/Fe" + binary, "/link", "/STACK:16777216"}
	}
	cmd := exec.CommandContext(ctx, driver, flags...)
	cmd.Dir, cmd.Stdout, cmd.Stderr = dir, out, stderr
	if err := cmd.Run(); err != nil {
		return fmt.Errorf("%s build (%s): %w", backend, driver, err)
	}
	info, err := os.Lstat(binary)
	if err != nil || !info.Mode().IsRegular() || (runtime.GOOS != "windows" && info.Mode().Perm()&0111 == 0) || info.Size() == 0 {
		return fmt.Errorf("%s build (%s): missing or invalid executable", backend, driver)
	}
	return os.Rename(binary, dest)
}
