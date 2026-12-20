package main

import (
	"net/http/httptest"
	"strings"
	"testing"
)

func TestContainers(t *testing.T) {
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
	const want = `{"names":["中","second"],"old":[[{"name":"中"}],[]],"other":[{"name":"copy"},{"name":"second"}],"rows":[[{"name":"中"},{"name":"second"}],[]]}`
	check("/static", "", 200, want)
	check("/dynamic/中", "", 200, want)
	check("/channel", "", 200, `{"a":[1,2,3,4],"b":[9,2,3,5]}`)
	const failed = `{"error":"internal server error"}`
	check("/bounds", `{"n":-1}`, 500, failed)
	check("/bounds", `{"n":1}`, 500, failed)
	check("/bounds", `{"n":"x"}`, 500, failed)
	check("/bounds", `{"n":0}`, 200, `{"xs":[2]}`)
	check("/depth", `{"s":"`+strings.Repeat("k", 63)+`"}`, 200, `{"n":1}`)
	check("/depth", `{"s":"`+strings.Repeat("k", 64)+`"}`, 500, failed)
	check("/limit", "", 500, failed)
	check("/list", `{"items":[[1]]}`, 400, `{"error":"invalid JSON object or field"}`)
	check("/list", `{"items":[1,2]}`, 200, `{"items":[1,2,3]}`)
}
