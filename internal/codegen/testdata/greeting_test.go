package main

import (
	"fmt"
	"net/http/httptest"
	"sync"
	"testing"
)

func TestGreeting(t *testing.T) {
	mux := routes()
	const html = "text/html; charset=utf-8"
	const json = "application/json; charset=utf-8"
	check := func(path string, status int, mime, want string) {
		t.Helper()
		w := httptest.NewRecorder()
		mux.ServeHTTP(w, httptest.NewRequest("GET", path, nil))
		if w.Code != status || w.Header().Get("Content-Type") != mime || w.Body.String() != want {
			t.Errorf("%s: got %d %v %q, want %d %s %q", path, w.Code, w.Header(), w.Body.String(), status, mime, want)
		}
	}
	check("/", 200, html, "<h1>你好，Gora</h1>")
	check("/hello/Gora", 200, html, "<h1>你好，Gora</h1>")
	check("/hello/%3Cb%3E%26", 200, html, "<h1>你好，&lt;b&gt;&amp;</h1>")
	check("/function", 200, json, `{"ok":true}`)
	check("/variable", 200, json, `{"ok":true}`)

	var wg sync.WaitGroup
	for i := 0; i < 32; i++ {
		wg.Add(1)
		go func(n int) {
			defer wg.Done()
			name := fmt.Sprintf("user%d", n)
			check("/hello/"+name, 200, html, "<h1>你好，"+name+"</h1>")
			check("/hi/"+name, 201, html, "<h1>你好，"+name+"</h1>")
		}(i)
	}
	wg.Wait()
}
