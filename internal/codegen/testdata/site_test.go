package main

import (
	"net/http/httptest"
	"testing"
)

func TestSite(t *testing.T) {
	mux := routes()
	const html = "text/html; charset=utf-8"
	for _, tc := range []struct{ path, mime, body string }{
		{"/", html, `<!doctype html><html lang="zh"><meta charset="utf-8"><title>Gora</title><h1>你好，Gora</h1></html>`},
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
