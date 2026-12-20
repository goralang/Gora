package main

import (
	"net/http/httptest"
	"strings"
	"testing"
)

func TestRenderLimits(t *testing.T) {
	mux := routes()
	for _, tc := range []struct {
		method, path, input string
		status              int
		mime, want          string
	}{
		{"POST", "/repeat", `{"text":"` + strings.Repeat("&", 12000) + `"}`, 500, "application/json", `{"error":"internal server error"}`},
		{"POST", "/repeat", `{"text":[1]}`, 500, "application/json", `{"error":"internal server error"}`},
		{"POST", "/repeat", `{"text":"{{.x}}"}`, 200, "text/html", strings.Repeat("{{.x}}", 300)},
		{"GET", "/link", "", 200, "text/html", `<a href="#ZgotmplZ">javascript:alert(1)</a>`},
		{"GET", "/fixed", "", 202, "text/html", "<!--original-->"},
	} {
		w := httptest.NewRecorder()
		mux.ServeHTTP(w, httptest.NewRequest(tc.method, tc.path, strings.NewReader(tc.input)))
		if w.Code != tc.status || w.Header().Get("Content-Type") != tc.mime+"; charset=utf-8" || w.Body.String() != tc.want {
			t.Errorf("%s: %d %v %.120s", tc.path, w.Code, w.Header(), w.Body.String())
		}
	}
}
