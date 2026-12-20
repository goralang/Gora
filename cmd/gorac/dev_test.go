package main

import (
	"bytes"
	"context"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"

	"github.com/goralang/Gora/internal/parser"
)

func writeInput(t *testing.T, name, body string) {
	t.Helper()
	if err := os.MkdirAll(filepath.Dir(name), 0755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(name, []byte(body), 0600); err != nil {
		t.Fatal(err)
	}
}

func TestDevUsage(t *testing.T) {
	src := filepath.Join(t.TempDir(), "main.gr")
	writeInput(t, src, `main()=>{print("should not run")}`)
	for _, args := range [][]string{{"dev"}, {"dev", src, "-o", "x"}, {"dev", src, "--", "x"}, {"dev", src, src}, {"dev", "x.html"}} {
		if got := run(args, io.Discard, io.Discard); got != 2 {
			t.Fatalf("%v returned %d", args, got)
		}
	}
	var out, log bytes.Buffer
	if got := run([]string{"dev", src}, &out, &log); got != 1 || out.Len() != 0 || !strings.Contains(log.String(), "requires an HTTP app") {
		t.Fatalf("%d: %s, %s", got, out.String(), log.String())
	}
	if got := run([]string{"dev", src + ".missing.gr"}, io.Discard, io.Discard); got != 1 {
		t.Fatalf("missing entry: %d", got)
	}
}

func TestDevInputs(t *testing.T) {
	dir := t.TempDir()
	src := filepath.Join(dir, "app.gr")
	const source = `layout base => file "view/base.html"
component nav => file "view/nav.html"
view home layout base => file "view/page.html"
view alias => file "view/page.html"
view invalid => file "../outside.html"
app 1 {static "/img" => "assets/public"}`
	writeInput(t, src, source)
	tree, err := parser.Parse(source)
	if err != nil {
		t.Fatal(err)
	}
	w := inputsFor(src, tree)
	if len(w.views) != 3 || len(w.dirs) != 1 {
		t.Fatalf("unexpected inputs: %+v", w)
	}
	last := w.current()
	changed := func(want bool) {
		t.Helper()
		next := w.current()
		if (next != last) != want {
			t.Fatalf("snapshot changed = %t, want %t", next != last, want)
		}
		last = next
	}
	for _, name := range []string{"view/base.html", "view/page.html", "view/nav.html", "assets/public/icons/a.svg"} {
		writeInput(t, filepath.Join(dir, name), "one")
		changed(true)
	}
	for _, name := range []string{"view/other.html", "other.gr", "assets/public/.env", "assets/public/.git/data", "assets/outside.css"} {
		writeInput(t, filepath.Join(dir, name), "ignore")
		changed(false)
	}
	css := filepath.Join(dir, "assets/public/icons/a.svg")
	info, err := os.Stat(css)
	if err != nil {
		t.Fatal(err)
	}
	writeInput(t, css, "two")
	if err := os.Chtimes(css, info.ModTime(), info.ModTime()); err != nil {
		t.Fatal(err)
	}
	changed(true)
	if err := os.Rename(css, css+".new"); err != nil {
		t.Fatal(err)
	}
	changed(true)
	if err := os.Remove(css + ".new"); err != nil {
		t.Fatal(err)
	}
	changed(true)
	writeInput(t, src, source+"\n")
	changed(true)
	changed(false)
}

func TestDevSkipsSymlinks(t *testing.T) {
	root, other := t.TempDir(), t.TempDir()
	link := filepath.Join(root, "link")
	if err := os.Symlink(other, link); err != nil {
		t.Skip(err)
	}
	w := devInputs{entry: filepath.Join(root, "missing.gr"), views: []string{"link/view.html"}, dirs: []string{"link/assets"}}
	initial := w.current()
	writeInput(t, filepath.Join(other, "view.html"), "outside")
	writeInput(t, filepath.Join(other, "assets", "app.js"), "outside")
	if w.current() != initial {
		t.Fatal("watcher followed symlink")
	}
	if err := os.Remove(link); err != nil {
		t.Fatal(err)
	}
	writeInput(t, filepath.Join(root, "link", "view.html"), "inside")
	if w.current() == initial {
		t.Fatal("replacement was missed")
	}
}

type devTestLog struct {
	mu  sync.Mutex
	buf bytes.Buffer
}

func (l *devTestLog) Write(data []byte) (int, error) {
	l.mu.Lock()
	defer l.mu.Unlock()
	return l.buf.Write(data)
}
func (l *devTestLog) String() string {
	l.mu.Lock()
	defer l.mu.Unlock()
	return l.buf.String()
}

func localListener(t *testing.T) net.Listener {
	t.Helper()
	l, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	return l
}

// Use a real generated process to exercise binding, rebuilds and reaping.
func TestDevReload(t *testing.T) {
	if testing.Short() {
		t.Skip("requires go build and loopback")
	}
	dir := t.TempDir()
	src := filepath.Join(dir, "main.gr")
	nav := filepath.Join(dir, "views", "nav.html")
	css := filepath.Join(dir, "assets", "site.css")
	writeInput(t, css, "v1")
	l := localListener(t)
	port := l.Addr().(*net.TCPAddr).Port
	l.Close()
	addr := fmt.Sprintf("127.0.0.1:%d", port)
	source := func(port int) string {
		return fmt.Sprintf(`component nav => file "views/nav.html"
view page => "{{component nav}}:{{.name}}"
app %d {
 static "/assets" => "assets"
 GET "/:name" (r) => {ret 200 view page,{name:r.name}}
}`, port)
	}
	writeInput(t, src, source(port))
	ctx, cancel := context.WithCancel(context.Background())
	done := make(chan struct{})
	var log devTestLog
	var result error
	go func() {
		defer close(done)
		result = runDev(ctx, src, "zh", io.Discard, &log)
	}()
	stop := sync.OnceFunc(func() {
		cancel()
		select {
		case <-done:
			if result != nil {
				t.Error(result)
			}
		case <-time.After(10 * time.Second):
			t.Error("dev did not stop")
		}
	})
	defer stop()
	wait := func(event string, count int) {
		t.Helper()
		timer := time.NewTimer(60 * time.Second)
		defer timer.Stop()
		for strings.Count(log.String(), event) < count {
			select {
			case <-done:
				t.Fatalf("unexpected exit: %v\n%s", result, log.String())
			case <-timer.C:
				t.Fatalf("waiting for %q (%d): %s", event, count, log.String())
			case <-time.After(25 * time.Millisecond):
			}
		}
	}
	client := http.Client{Transport: &http.Transport{DisableKeepAlives: true}, Timeout: 3 * time.Second}
	check := func(path, want string) {
		t.Helper()
		resp, err := client.Get("http://" + addr + path)
		if err != nil {
			t.Fatalf("%v\n%s", err, log.String())
		}
		defer resp.Body.Close()
		body, err := io.ReadAll(resp.Body)
		if err != nil || resp.StatusCode != 200 || string(body) != want {
			t.Fatalf("%s: %d %q, %v\n%s", path, resp.StatusCode, body, err, log.String())
		}
	}
	wait("[E056]", 1)
	writeInput(t, nav, "first")
	wait("serving http://", 1)
	check("/Gora", "first:Gora")
	check("/assets/site.css", "v1")
	writeInput(t, nav, "{{bad}}")
	wait("[E046]", 1)
	wait("keeping previous", 1)
	check("/Gora", "first:Gora")
	writeInput(t, nav, "second")
	writeInput(t, nav, "third")
	wait("serving http://", 2)
	check("/Gora", "third:Gora")
	writeInput(t, css, "v2")
	wait("serving http://", 3)
	check("/assets/site.css", "v2")
	writeInput(t, src, "app 0")
	wait("[E006]", 1)
	check("/Gora", "third:Gora")
	// A busy new port is not evidence that our own server is ready.
	busy := localListener(t)
	defer busy.Close()
	writeInput(t, src, source(busy.Addr().(*net.TCPAddr).Port))
	wait("server exited before listening", 1)
	check("/Gora", "third:Gora")
	// Re-saving the unchanged entry must retry after the conflict is fixed.
	newAddr := busy.Addr().String()
	busy.Close()
	mtime := time.Now().Add(3 * time.Second)
	if err := os.Chtimes(src, mtime, mtime); err != nil {
		t.Fatal(err)
	}
	wait("serving http://", 4)
	addr = newAddr
	check("/Gora", "third:Gora")
	// Switch back to a static-only service, with a new set of dependencies.
	writeInput(t, src, fmt.Sprintf(`app %d {GET "/" => {ret 200 html "new"}}`, port))
	wait("serving http://", 5)
	addr = fmt.Sprintf("127.0.0.1:%d", port)
	check("/", "new")
	stop()
	free, err := net.Listen("tcp4", addr)
	if err != nil {
		t.Fatal("server still listening after cancellation:", err)
	}
	free.Close()
}
