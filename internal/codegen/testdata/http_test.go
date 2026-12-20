package main

import (
	"encoding/json"
	"fmt"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
)

func TestRequests(t *testing.T) {
	mux := routes()
	check := func(method, path, body string, status int, want string) {
		t.Helper()
		w := httptest.NewRecorder()
		mux.ServeHTTP(w, httptest.NewRequest(method, path, strings.NewReader(body)))
		if w.Code != status || !json.Valid(w.Body.Bytes()) || w.Header().Get("Content-Type") != "application/json; charset=utf-8" || want != "" && w.Body.String() != want {
			t.Errorf("%s %s: got %d %.200s, want %d %s", method, path, w.Code, w.Body.String(), status, want)
		}
	}
	check("GET", "/ping", "", 200, `{"status":"ok"}`)
	check("GET", "/user/1", "", 200, `{"id":"1","name":"Zack","role":"admin"}`)
	check("GET", "/user/2", "", 404, `{"error":"user not found"}`)
	check("GET", "/user/me", "", 200, `{"name":"me"}`)
	check("GET", "/pair/one/two%2Fthree", "", 200, `{"member":"two/three","team":"one"}`)
	check("GET", "/bad", "", 500, `{"error":"internal server error"}`)
	check("POST", "/user/skip", "invalid", 200, `{"ignored":true}`)
	check("POST", "/hello/Gora", `{"greeting":"你好"}`, 200, `{"message":"你好, Gora"}`)
	check("POST", "/hello/Gora", "{}", 400, "")
	check("POST", "/echo", `{"nested":[1,true,null],"n":9007199254740993}`, 201, `{"received":{"n":9007199254740993,"nested":[1,true,null]}}`)
	check("POST", "/raw", "{}", 200, "{}")
	for _, bad := range []string{"", "null", "true", "[]", "42", "{", "{} {}", "{} trailing", "{\"x\":\"\xff\"}"} {
		check("POST", "/echo", bad, 400, "")
	}
	limit := "{}" + strings.Repeat(" ", (1<<20)-2)
	check("POST", "/echo", limit, 201, `{"received":{}}`)
	check("POST", "/echo", limit+" ", 413, "")
	var wg sync.WaitGroup
	for i := 0; i < 64; i++ {
		wg.Add(1)
		go func(i int) {
			defer wg.Done()
			check("POST", fmt.Sprintf("/user/%d", i), fmt.Sprintf(`{"n":%d}`, i), 200, fmt.Sprintf(`{"id":"%d","next":%d,"original":%d}`, i, i+1, i))
		}(i)
	}
	wg.Wait()
}
