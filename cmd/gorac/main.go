// Command gorac compiles a Gora entry file and its dependencies.
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
	"runtime"
	"strings"
	"syscall"
	"time"

	"github.com/goralang/Gora/internal/codegen"
	"github.com/goralang/Gora/internal/diag"
	"github.com/goralang/Gora/internal/llvm"
	"github.com/goralang/Gora/internal/lower"
	"github.com/goralang/Gora/internal/modules"
	"github.com/goralang/Gora/internal/native"
	"github.com/goralang/Gora/internal/sema"
)

const usage = `Usage: gorac [--lang=en|zh] [--backend=go|native|llvm] <check|emit|build|run> FILE.gr [-o OUTPUT]
       gorac [--lang=en|zh] ir FILE.gr
       gorac [--lang=en|zh] dev FILE.gr
       gorac [--lang=en|zh] fmt [-w|--check] FILE.gr...
       gorac version

  native  experimental CLI and HTTP backend (C++17 for build and run)
  llvm    experimental self-hosting CLI backend (Clang for build and run)
  version show version, revision, Go toolchain and platform
  fmt     print formatted source, write with -w or list changes with --check
  check   validate syntax and semantics
  ir      write verified Gora IR as JSON to stdout
  emit    write Go, native C++17 or LLVM IR to stdout
  build   build an executable (default: server or program)
  dev     watch an HTTP app, rebuild and restart on 127.0.0.1
  run     execute the program (append -- ARG... to pass arguments)`

func main() { os.Exit(run(os.Args[1:], os.Stdout, os.Stderr)) }

func run(args []string, out, stderr io.Writer) int {
	if len(args) == 1 && (args[0] == "--help" || args[0] == "-h") {
		fmt.Fprintln(out, usage)
		return 0
	}
	if len(args) == 1 && (args[0] == "version" || args[0] == "--version" || args[0] == "-v") {
		fmt.Fprintln(out, versionString())
		return 0
	}
	lang, dest, backend := "en", "", ""
	var pos, programArgs []string
	for i := 0; i < len(args); i++ {
		a := args[i]
		switch {
		case (a == "--backend=go" || a == "--backend=native" || a == "--backend=llvm") && backend == "":
			backend = strings.TrimPrefix(a, "--backend=")
		case a == "fmt" && backend == "" && len(pos) == 0 && dest == "":
			return runFmt(args[i+1:], lang, out, stderr)
		case a == "--" && len(pos) == 2 && pos[0] == "run":
			programArgs = args[i+1:]
			i = len(args)
		case a == "--lang=en" || a == "--lang=zh":
			lang = strings.TrimPrefix(a, "--lang=")
		case a == "-o" && dest == "" && i+1 < len(args) && args[i+1] != "" && !strings.HasPrefix(args[i+1], "-"):
			i++
			dest = args[i]
		case strings.HasPrefix(a, "-"):
			fmt.Fprintln(stderr, usage)
			return 2
		default:
			pos = append(pos, a)
		}
	}
	if len(pos) != 2 || filepath.Ext(pos[1]) != ".gr" {
		fmt.Fprintln(stderr, usage)
		return 2
	}
	mode := pos[0]
	valid := mode == "check" || mode == "emit" || mode == "build" || mode == "run" || ((mode == "dev" || mode == "ir") && backend == "")
	if !valid || (dest != "" && mode != "build") {
		fmt.Fprintln(stderr, usage)
		return 2
	}
	if err := compile(backend, mode, pos[1], dest, lang, out, stderr, programArgs...); err != nil {
		if exit, ok := err.(*exec.ExitError); ok && exit.ExitCode() >= 0 {
			return exit.ExitCode()
		}
		fmt.Fprintln(stderr, err)
		return 1
	}
	return 0
}

func compile(backend, mode, path, dest, lang string, out, stderr io.Writer, programArgs ...string) error {
	if mode == "dev" {
		ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
		defer stop()
		return runDev(ctx, path, lang, out, stderr)
	}
	build, err := modules.Load(path)
	var app *sema.Service
	if err == nil {
		app, err = sema.CheckDir(build.App, filepath.Dir(path))
	}
	if err != nil {
		return buildError(err, build, lang)
	}
	program, err := lower.Program(app)
	if err != nil {
		return err
	}
	if mode == "ir" {
		enc := json.NewEncoder(out)
		enc.SetIndent("", "  ")
		enc.SetEscapeHTML(false)
		return enc.Encode(program)
	}
	if mode == "check" {
		if backend == "native" {
			return buildError(native.Check(program), build, lang)
		}
		if backend == "llvm" {
			return buildError(llvm.Check(program), build, lang)
		}
		return nil
	}
	generate, builder := codegen.Generate, buildGo
	if backend == "native" {
		generate, builder = native.Generate, buildNative
	} else if backend == "llvm" {
		generate, builder = llvm.Generate, buildLLVM
	}
	code, err := generate(program)
	if err != nil {
		return buildError(err, build, lang)
	}
	if mode == "emit" {
		_, err = out.Write(code)
		return err
	}

	dir, err := os.MkdirTemp("", "gorac-*")
	if err != nil {
		return err
	}
	defer os.RemoveAll(dir)
	defaultName := dest == ""
	if mode == "run" {
		dest = filepath.Join(dir, "server")
	} else if dest == "" {
		dest = "server"
		if program.Port == 0 {
			dest = "program"
		}
	}
	if defaultName && runtime.GOOS == "windows" {
		dest += ".exe"
	}
	dest, err = filepath.Abs(dest)
	if err != nil {
		return err
	}
	if info, err := os.Stat(dest); err == nil {
		if info.IsDir() || build.IsInput(info) || app.IsViewFile(info) {
			return fmt.Errorf("invalid output path %q", dest)
		}
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	if err = builder(ctx, dir, dest, code, out, stderr); err != nil {
		return err
	}
	if mode == "build" {
		return nil
	}
	server := exec.CommandContext(ctx, dest, programArgs...)
	server.Stdout, server.Stderr = out, stderr
	err = server.Run()
	if ctx.Err() != nil {
		return nil
	}
	return err
}

func buildError(err error, build *modules.Build, lang string) error {
	if d, ok := err.(*diag.Error); ok {
		file, src, local := build.Diagnostic(d)
		return sourceError(&local, file, src, lang)
	}
	return err
}

func sourceError(err error, path, src, lang string) error {
	if d, ok := err.(*diag.Error); ok {
		return fmt.Errorf("%s", d.Render(path, src, lang))
	}
	return err
}

func buildGo(ctx context.Context, dir, dest string, code []byte, out, stderr io.Writer) error {
	if err := os.WriteFile(filepath.Join(dir, "main.go"), code, 0600); err != nil {
		return err
	}
	build := exec.CommandContext(ctx, "go", "build", "-o", dest, "main.go")
	// Let the Go driver cancel its own compiler and linker jobs on interrupt.
	if runtime.GOOS != "windows" {
		build.Cancel = func() error { return build.Process.Signal(os.Interrupt) }
	}
	build.WaitDelay = 3 * time.Second
	build.Dir = dir
	build.Stdout, build.Stderr = out, stderr
	if err := build.Run(); err != nil {
		return fmt.Errorf("go build: %w", err)
	}
	return nil
}
