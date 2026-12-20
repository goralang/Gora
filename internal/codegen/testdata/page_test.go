package main

import (
	"net/http/httptest"
	"strings"
	"testing"
)

func TestPages(t *testing.T) {
	mux := routes()
	const html = "text/html; charset=utf-8"
	const json = "application/json; charset=utf-8"
	for _, tc := range []struct {
		method, path, input string
		status              int
		mime, body          string
	}{
		{"GET", "/", "", 200, html, "<b>&lt;&amp;</b>"},
		{"GET", "/task", "", 200, html, "<p>a&amp;b</p>"},
		{"POST", "/page", `{"mode":"empty"}`, 404, html, ""},
		{"POST", "/page", `{"mode":"json"}`, 200, json, `{"ok":true}`},
		{"POST", "/page", `{"mode":"html","url":"a"}`, 400, json, `{"error":"invalid JSON object or field"}`},
		{"POST", "/page", `{"mode":"html","url":"a","label":[1]}`, 500, json, `{"error":"internal server error"}`},
		{"POST", "/page", `{"mode":"html","url":"javascript:alert(1)","label":"<b>&"}`, 201, html, `<a href="#ZgotmplZ">&lt;b&gt;&amp;</a>`},
		{"POST", "/page", `{"mode":"html","url":"/ok","label":"{{.url}}"}`, 201, html, `<a href="/ok">{{.url}}</a>`},
	} {
		w := httptest.NewRecorder()
		mux.ServeHTTP(w, httptest.NewRequest(tc.method, tc.path, strings.NewReader(tc.input)))
		if w.Code != tc.status || w.Header().Get("Content-Type") != tc.mime || w.Body.String() != tc.body {
			t.Errorf("%s %s: %d %v %q", tc.path, tc.input, w.Code, w.Header(), w.Body.String())
		}
	}
}
