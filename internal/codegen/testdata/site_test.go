package main

import (
	"net/http/httptest"
	"strings"
	"testing"
)

func TestSite(t *testing.T) {
	mux := routes()
	const html = "text/html; charset=utf-8"
	for _, tc := range []struct{ path, mime, body string }{
		{"/", html, `<!doctype html><html lang="zh"><meta charset="utf-8"><title>Gora</title><link rel="stylesheet" href="/assets/site.css"><h1>你好，Gora</h1></html>`},
		{"/hello/%3Cb%3E%26%22%27", html, "<h1>你好，&lt;b&gt;&amp;&#34;&#39;</h1>"},
		{"/hello/Gora", html, "<h1>你好，Gora</h1>"},
		{"/api/ping", "application/json; charset=utf-8", `{"status":"ok"}`},
	} {
		w := httptest.NewRecorder()
		mux.ServeHTTP(w, httptest.NewRequest("GET", tc.path, nil))
		if w.Code != 200 || w.Header().Get("Content-Type") != tc.mime || w.Body.String() != tc.body {
			t.Errorf("%s: %d %v %q", tc.path, w.Code, w.Header(), w.Body.String())
		}
	}
}

func TestAssets(t *testing.T) {
	mux := routes()
	request := func(method, path string) *httptest.ResponseRecorder {
		w := httptest.NewRecorder()
		mux.ServeHTTP(w, httptest.NewRequest(method, path, nil))
		return w
	}
	css := request("GET", "/assets/site.css?v=1")
	if css.Code != 200 || !strings.HasPrefix(css.Header().Get("Content-Type"), "text/css") || !strings.Contains(css.Body.String(), "color-scheme:") {
		t.Fatalf("stylesheet: %d %v %q", css.Code, css.Header(), css.Body.String())
	}
	if w := request("HEAD", "/assets/site.css"); w.Code != 200 || w.Body.Len() != 0 || w.Header().Get("Content-Length") == "" {
		t.Fatalf("HEAD: %v", w)
	}
	if w := request("POST", "/assets/site.css"); w.Code != 405 {
		t.Fatalf("POST: %v", w)
	}
	for _, path := range []string{"/assets/", "/assets/missing.css", "/assets/%2e%2e/site.gr", "/assets/..%2fsite.gr", "/assets/%252e%252e%252fsite.gr", "/assets/..%5Csite.gr", "/assets/.env", "/assets2/site.css"} {
		if w := request("GET", path); w.Code != 404 {
			t.Errorf("%s: got %d", path, w.Code)
		}
	}
	// ServeMux may canonicalize literal dot segments before dispatching.
	w := request("GET", "/assets/../site.gr")
	if w.Code == 301 || w.Code == 307 {
		if w.Header().Get("Location") != "/site.gr" {
			t.Fatalf("redirect: %v", w.Header())
		}
		w = request("GET", "/site.gr")
	}
	if w.Code != 404 {
		t.Errorf("dot segments: %d", w.Code)
	}
	r := httptest.NewRequest("GET", "/assets/site.css", nil)
	r.Header.Set("Range", "bytes=0-4")
	w = httptest.NewRecorder()
	mux.ServeHTTP(w, r)
	if w.Code != 206 || w.Body.String() != ":root" || w.Header().Get("X-Content-Type-Options") != "nosniff" {
		t.Fatalf("range: %v", w)
	}
}
