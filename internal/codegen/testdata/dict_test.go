package main

import (
	"net/http/httptest"
	"strings"
	"testing"
)

func TestDictionary(t *testing.T) {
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
	const want = `{"after":["中","empty"],"before":["中"],"first":2,"last":4,"missing":true,"present":true}`
	check("/static", "", 200, want)
	check("/dynamic/中", "", 200, want)
	check("/channel", "", 200, `{"sum":4,"value":2}`)
	const failed = `{"error":"internal server error"}`
	check("/key", `{"key":1}`, 500, failed)
	check("/value", `{"value":[1]}`, 200, `{"value":[1]}`)
	check("/value", `{"value":{}}`, 500, failed)
	check("/object", `{"a":2}`, 500, failed)
	check("/limit", `{"value":"`+strings.Repeat("a", 16384)+`","keys":"`+strings.Repeat("k", 1024)+`"}`, 500, failed)
	check("/value", `{"value":"ok"}`, 200, `{"value":"ok"}`)
}
