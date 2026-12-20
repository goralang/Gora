package main

import (
	"net/http/httptest"
	"strings"
	"testing"
)

func TestNestedOutput(t *testing.T) {
	mux := routes()
	check := func(path, body string, status int, want string) {
		t.Helper()
		method := "GET"
		if body != "" {
			method = "POST"
		}
		w := httptest.NewRecorder()
		mux.ServeHTTP(w, httptest.NewRequest(method, path, strings.NewReader(body)))
		if w.Code != status || w.Body.String() != want {
			t.Errorf("%s: %d %.200s", path, w.Code, w.Body.String())
		}
	}
	const token = `{"span":{"end":3,"start":0},"text":"abc"}`
	check("/static", "", 200, token)
	check("/word/abc", "", 200, token)
	check("/lookup", `{"text":""}`, 422, `{"code":"empty","message":"缺少单词","span":{"end":0,"start":0}}`)
	check("/mutable", "", 422, `{"end":0}`)
	const failed = `{"error":"internal server error"}`
	check("/span", `{"span":{"start":0,"end":3}}`, 500, failed)
	for _, path := range []string{"/wrong", "/object", "/legacy", "/untyped", "/bad-ok", "/bad-err", "/bad-result", "/bad-forward", "/limit/x"} {
		check(path, "", 500, failed)
		check("/lookup", `{"text":"abc"}`, 200, token)
	}
}
