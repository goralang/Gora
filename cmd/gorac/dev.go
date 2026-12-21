package main

import (
	"context"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"sync"
	"time"

	"github.com/goralang/Gora/internal/ast"
	"github.com/goralang/Gora/internal/codegen"
	"github.com/goralang/Gora/internal/lower"
	"github.com/goralang/Gora/internal/modules"
	"github.com/goralang/Gora/internal/sema"
)

const devPoll = 250 * time.Millisecond

// The compiler, supervisor and running app may write concurrently.
type devWriter struct {
	mu *sync.Mutex
	w  io.Writer
}

func (w devWriter) Write(p []byte) (int, error) {
	w.mu.Lock()
	defer w.mu.Unlock()
	return w.w.Write(p)
}

type devSession struct {
	path, lang, dir string
	out, stderr     io.Writer
	inputs          devInputs
	built           *devState // last attempt, nil if discarded during a save
	active          *devServer
}

func runDev(ctx context.Context, path, lang string, out, stderr io.Writer) error {
	src, err := readEntry(path)
	if err != nil {
		return err
	}
	if _, err := exec.LookPath("go"); err != nil {
		return err
	}
	temp, err := filepath.Abs(os.TempDir())
	if err != nil {
		return err
	}
	dir, err := os.MkdirTemp(temp, ".gorac-dev-*")
	if err != nil {
		return err
	}
	defer os.RemoveAll(dir)
	var mu sync.Mutex
	d := devSession{path: path, lang: lang, dir: dir, out: devWriter{&mu, out}, stderr: devWriter{&mu, stderr}}
	defer func() {
		if d.active != nil {
			d.active.stop()
		}
	}()
	fmt.Fprintf(d.stderr, "gorac dev: watching %s\n", path)
	if err := d.reload(ctx, src, nil, true); err != nil {
		return err
	}

	// Require two identical samples before rebuilding. This coalesces bursts
	// of writes and temporary removals during an editor's atomic save.
	tick := time.NewTicker(devPoll)
	defer tick.Stop()
	var pending *devState
	for {
		var exited <-chan struct{}
		if d.active != nil {
			exited = d.active.done
		}
		select {
		case <-ctx.Done():
			return nil
		case <-exited:
			if ctx.Err() != nil {
				return nil
			}
			fmt.Fprintf(d.stderr, "gorac dev: server exited (%v), waiting for changes\n", d.active.err)
			os.RemoveAll(d.active.dir)
			d.active = nil
		case <-tick.C:
			src, err := readEntry(path)
			state := d.inputs.snapshot(src, err)
			switch {
			case d.built != nil && state == *d.built:
				pending = nil
			case pending == nil || state != *pending:
				pending = &state
			default:
				pending = nil
				if err := d.reload(ctx, src, err, false); err != nil {
					return err
				}
			}
		}
	}
}

func (d *devSession) reload(ctx context.Context, src string, readErr error, first bool) error {
	build := &modules.Build{}
	err := readErr
	if err == nil {
		build, err = modules.LoadSource(d.path, src)
	}
	tree := build.App
	d.inputs = inputsFor(d.path, tree)
	d.inputs.libraries = build.Inputs
	snapshot := d.inputs.withLibraries(src, readErr, build.Inputs.Loaded)
	d.built = &snapshot
	if tree != nil && tree.Port == nil {
		err = errors.New("gorac dev requires an HTTP app")
		if first {
			return err
		}
	}
	if err == nil {
		fmt.Fprintln(d.stderr, "gorac dev: building")
		err = d.rebuild(ctx, tree)
	}
	if err != nil && ctx.Err() == nil {
		fmt.Fprintln(d.stderr, buildError(err, build, d.lang))
		if d.active != nil {
			fmt.Fprintln(d.stderr, "gorac dev: keeping previous server, waiting for changes")
		} else {
			fmt.Fprintln(d.stderr, "gorac dev: waiting for changes")
		}
	}
	return nil
}

func (d *devSession) rebuild(ctx context.Context, tree *ast.App) error {
	app, err := sema.CheckDir(tree, filepath.Dir(d.path))
	if err != nil {
		return err
	}
	program, err := lower.Program(app)
	if err != nil {
		return err
	}
	code, err := codegen.GenerateDev(program)
	if err != nil {
		return err
	}
	dir, err := os.MkdirTemp(d.dir, "build-*")
	if err != nil {
		return err
	}
	next := &devServer{port: app.Port, dir: dir}
	defer func() {
		if d.active != next {
			os.RemoveAll(dir)
		}
	}()
	if err = buildGo(ctx, dir, next.executable(), code, d.out, d.stderr); err != nil {
		return err
	}
	if ctx.Err() != nil {
		return ctx.Err()
	}
	if d.inputs.current() != *d.built {
		// Even if the editor restores these exact bytes, this version never ran.
		d.built = nil
		fmt.Fprintln(d.stderr, "gorac dev: inputs changed during build, discarding stale result")
		return nil
	}

	// A different port can be acquired before stopping the previous app.
	// On the same port keep its executable until the candidate is ready.
	old := d.active
	if old != nil && old.port == next.port {
		old.stop()
		d.active = nil
	}
	if err := next.start(ctx, d.out, d.stderr); err != nil {
		if old != nil && d.active == nil && ctx.Err() == nil {
			if rollback := old.start(ctx, d.out, d.stderr); rollback != nil {
				os.RemoveAll(old.dir)
				return fmt.Errorf("%w; could not restart previous server: %v", err, rollback)
			}
			d.active = old
		}
		return err
	}
	if old != nil {
		if d.active != nil {
			old.stop()
		}
		os.RemoveAll(old.dir)
	}
	d.active = next
	fmt.Fprintf(d.stderr, "gorac dev: serving http://127.0.0.1:%d (pid %d)\n", next.port, next.cmd.Process.Pid)
	return nil
}

type devServer struct {
	dir  string
	port int
	cmd  *exec.Cmd
	done chan struct{}
	err  error // read only after done closes
}

func (s *devServer) executable() string {
	name := "server"
	if runtime.GOOS == "windows" {
		name += ".exe"
	}
	return filepath.Join(s.dir, name)
}

func (s *devServer) start(ctx context.Context, out, stderr io.Writer) error {
	ready := filepath.Join(s.dir, "ready")
	if err := os.Remove(ready); err != nil && !os.IsNotExist(err) {
		return err
	}
	s.cmd = exec.CommandContext(ctx, s.executable(), ready)
	s.cmd.Stdout, s.cmd.Stderr = out, stderr
	if err := s.cmd.Start(); err != nil {
		return err
	}
	s.done = make(chan struct{})
	go func() {
		s.err = s.cmd.Wait()
		close(s.done)
	}()

	// Only this child can signal readiness; probing the port could mistake
	// an unrelated process for the newly built server.
	tick := time.NewTicker(20 * time.Millisecond)
	defer tick.Stop()
	timeout := time.NewTimer(10 * time.Second)
	defer timeout.Stop()
	for {
		select {
		case <-s.done:
			return fmt.Errorf("gorac dev: server exited before listening on port %d (%v)", s.port, s.err)
		case <-ctx.Done():
			s.stop()
			return ctx.Err()
		case <-timeout.C:
			s.stop()
			return fmt.Errorf("gorac dev: startup timed out on port %d", s.port)
		case <-tick.C:
			if _, err := os.Stat(ready); err == nil {
				return nil
			}
		}
	}
}

func (s *devServer) stop() {
	_ = s.cmd.Process.Kill()
	<-s.done
}
