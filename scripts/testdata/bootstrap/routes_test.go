package main

import (
	"net/http/httptest"
	"strings"
	"testing"
)

// Exercise generated handlers without binding a network port.
func TestRoutes(t *testing.T) {
	mux := routes()
	for _, tc := range []struct {
		method, path, input string
		status              int
		body                string
	}{
		{"GET", "/ping", "", 200, "{\"status\":\"ok\"}"},
		{"GET", "/user/1", "", 200, "{\"id\":\"1\",\"name\":\"Zack\",\"role\":\"admin\"}"},
		{"GET", "/user/2", "", 404, "{\"error\":\"user not found\"}"},
		{"POST", "/hello/Gora", "{\"greeting\":\"你好\"}", 200, "{\"message\":\"你好, Gora\"}"},
		{"POST", "/echo", "{}", 201, "{\"received\":{}}"},
		{"POST", "/echo", "{", 400, "{\"error\":\"invalid JSON object or field\"}"},
	} {
		rec := httptest.NewRecorder()
		mux.ServeHTTP(rec, httptest.NewRequest(tc.method, tc.path, strings.NewReader(tc.input)))
		if rec.Code != tc.status || rec.Body.String() != tc.body || rec.Header().Get("Content-Type") != "application/json; charset=utf-8" {
			t.Errorf("%s %s: got %d %v %q", tc.method, tc.path, rec.Code, rec.Header(), rec.Body)
		}
	}
}
