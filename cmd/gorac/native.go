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

// Link in a private directory on the destination filesystem. A failing linker
// must not truncate the previous executable or follow an output symlink.
func buildNative(ctx context.Context, dir, dest string, code []byte, out, stderr io.Writer) error {
	if runtime.GOOS != "linux" && runtime.GOOS != "darwin" && runtime.GOOS != "windows" {
		return fmt.Errorf("native build requires Linux, macOS or Windows")
	}
	if info, err := os.Lstat(dest); err == nil && !info.Mode().IsRegular() {
		return fmt.Errorf("invalid output path %q", dest)
	}
	if err := os.WriteFile(filepath.Join(dir, "main.cpp"), code, 0600); err != nil {
		return err
	}
	stage, err := os.MkdirTemp(filepath.Dir(dest), ".gorac-native-*")
	if err != nil {
		return err
	}
	defer os.RemoveAll(stage)
	binary := filepath.Join(stage, "program")
	driver := os.Getenv("CXX")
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
	flags := []string{"-std=c++17", "-O1", "-pthread", "main.cpp", "-o", binary}
	if runtime.GOOS == "windows" {
		binary += ".exe"
		flags = []string{"/nologo", "/std:c++17", "/utf-8", "/EHsc", "/bigobj", "/O1", "main.cpp", "/Fe" + binary, "/link", "/STACK:16777216"}
	}
	cmd := exec.CommandContext(ctx, driver, flags...)
	cmd.Dir, cmd.Stdout, cmd.Stderr = dir, out, stderr
	if err := cmd.Run(); err != nil {
		return fmt.Errorf("native build (%s): %w", driver, err)
	}
	info, err := os.Lstat(binary)
	if err != nil || !info.Mode().IsRegular() || (runtime.GOOS != "windows" && info.Mode().Perm()&0111 == 0) || info.Size() == 0 {
		return fmt.Errorf("native build (%s): missing or invalid executable", driver)
	}
	return os.Rename(binary, dest)
}
