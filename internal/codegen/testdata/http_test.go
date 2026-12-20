package main

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
	"time"
)

func TestRequests(t *testing.T) {
	mux := routes()
	check := func(t *testing.T, method, path, body string, status int, want string) {
		t.Helper()
		w := httptest.NewRecorder()
		mux.ServeHTTP(w, httptest.NewRequest(method, path, strings.NewReader(body)))
		if w.Code != status || !json.Valid(w.Body.Bytes()) || w.Header().Get("Content-Type") != "application/json; charset=utf-8" || want != "" && w.Body.String() != want {
			t.Errorf("%s %s: got %d %.200s, want %d %s", method, path, w.Code, w.Body.String(), status, want)
		}
	}
	for _, path := range []string{"/fields", "/named"} {
		for _, body := range []string{
			`{"label":"g","n":"1","valid":false}`,
			`{"label":true,"n":1,"valid":false}`,
			`{"label":"g","n":1,"valid":0}`,
			`{"label":"g","n":[1],"valid":true}`,
			`{"label":"g","n":{},"valid":true}`,
		} {
			check(t, "POST", path, body, 500, `{"error":"internal server error"}`)
		}
		check(t, "POST", path, `{"label":"g","valid":true}`, 400, "")
		check(t, "POST", path, strings.Repeat(" ", (1<<20)+1), 413, "")
		check(t, "POST", path, `{"valid":false,"n":0,"label":"中"}`, 200, `{"extra":null,"label":"中","n":0,"valid":false}`)
	}
	const lengths = `{"bytes":7,"last":"😀","points":2,"prefix":3}`
	check(t, "GET", "/length", "", 200, lengths)
	check(t, "POST", "/length", `{"text":"中😀"}`, 200, lengths)
	check(t, "POST", "/length", `{"text":[1,2]}`, 500, `{"error":"internal server error"}`)
	check(t, "POST", "/length", `{}`, 400, "")
	check(t, "GET", "/sample", "", 200, `{"joined":"two/three/four","prefix":"你好"}`)
	check(t, "POST", "/token", `{"text":"   "}`, 200, `{"kind":"empty","val":null}`)
	check(t, "POST", "/token", `{"text":" 中文a "}`, 200, `{"kind":"word","val":"中文A"}`)
	check(t, "POST", "/slice", `{"text":"你好😀"}`, 200, `{"absent":true,"blank":null,"count":3,"last":"😀","prefix":"你好","seq":"b-c-d"}`)
	check(t, "POST", "/slice", `{"text":"a"}`, 500, "")
	check(t, "GET", "/ping", "", 200, `{"status":"ok"}`)
	check(t, "GET", "/user/1", "", 200, `{"id":"1","name":"Zack","role":"admin"}`)
	check(t, "GET", "/user/2", "", 404, `{"error":"user not found"}`)
	check(t, "GET", "/user/me", "", 200, `{"name":"me"}`)
	check(t, "GET", "/pair/one/two%2Fthree", "", 200, `{"member":"two/three","team":"one"}`)
	check(t, "GET", "/bad", "", 500, `{"error":"internal server error"}`)
	check(t, "POST", "/user/skip", "invalid", 200, `{"ignored":true}`)
	const greeting = `{"greeting":"你好"}`
	const message = `{"message":"你好, Gora"}`
	const invalid = `{"error":"invalid JSON object or field"}`
	padded := greeting + strings.Repeat(" ", (1<<20)-len(greeting))
	for _, tc := range []struct {
		name, body string
		status     int
		want       string
	}{
		{"valid", greeting, 200, message},
		{"missing", "{}", 400, invalid},
		{"malformed", `{"greeting":`, 400, invalid},
		{"wrong operand type", `{"greeting":42}`, 500, `{"error":"internal server error"}`},
		{"at limit", padded, 200, message},
		{"over limit", padded + " ", 413, `{"error":"request body too large"}`},
	} {
		t.Run("hello/"+tc.name, func(t *testing.T) {
			check(t, "POST", "/hello/Gora", tc.body, tc.status, tc.want)
			if tc.status >= 400 {
				check(t, "POST", "/hello/Gora", greeting, 200, message)
			}
		})
	}
	check(t, "POST", "/echo", `{"nested":[1,true,null],"n":9007199254740993}`, 201, `{"received":{"n":9007199254740993,"nested":[1,true,null]}}`)
	check(t, "POST", "/raw", "{}", 200, "{}")
	for _, bad := range []string{"", "null", "true", "[]", "42", "{", "{} {}", "{} trailing", "{\"x\":\"\xff\"}"} {
		check(t, "POST", "/echo", bad, 400, "")
	}
	limit := "{}" + strings.Repeat(" ", (1<<20)-2)
	check(t, "POST", "/echo", limit, 201, `{"received":{}}`)
	check(t, "POST", "/echo", limit+" ", 413, "")
	check(t, "GET", "/numbers", "", 200, `{"count":3,"first":2,"sum":10}`)
	check(t, "GET", "/stream", "", 200, `{"sum":6}`)
	check(t, "GET", "/fan", "", 200, `{"sum":6}`)
	check(t, "GET", "/orphan", "", 200, "{}")
	check(t, "GET", "/closed", "", 200, "{}")
	check(t, "GET", "/broken", "", 500, "")
	check(t, "POST", "/sum", `{"numbers":[]}`, 200, `{"count":0,"sum":0}`)
	check(t, "POST", "/sum", `{"numbers":[null]}`, 400, "")
	check(t, "POST", "/first", `{"items":["abc","b"]}`, 200, `{"first":"abc"}`)
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Millisecond)
	defer cancel()
	w := httptest.NewRecorder()
	mux.ServeHTTP(w, httptest.NewRequest("GET", "/blocked", nil).WithContext(ctx))
	if w.Code != 504 {
		t.Errorf("deadline returned %d", w.Code)
	}
	var wg sync.WaitGroup
	for i := 0; i < 64; i++ {
		wg.Add(1)
		go func(i int) {
			defer wg.Done()
			check(t, "POST", "/sum", fmt.Sprintf(`{"numbers":[1,2,%d]}`, i), 200, fmt.Sprintf(`{"count":3,"sum":%d}`, i+3))
			check(t, "GET", "/fan", "", 200, `{"sum":6}`)
			check(t, "POST", fmt.Sprintf("/user/%d", i), fmt.Sprintf(`{"n":%d}`, i), 200, fmt.Sprintf(`{"id":"%d","next":%d,"original":%d}`, i, i+1, i))
		}(i)
	}
	wg.Wait()
}

func TestCORSDisabled(t *testing.T) {
	mux := routes()
	for _, method := range []string{"OPTIONS", "GET"} {
		r := httptest.NewRequest(method, "/ping", nil)
		r.Header.Set("Origin", "http://localhost:5173")
		if method == "OPTIONS" {
			r.Header.Set("Access-Control-Request-Method", "GET")
		}
		w := httptest.NewRecorder()
		mux.ServeHTTP(w, r)
		if w.Header().Get("Access-Control-Allow-Origin") != "" || w.Header().Get("Vary") != "" || method == "OPTIONS" && w.Code != 405 || method == "GET" && w.Code != 200 {
			t.Errorf("%s: %v", method, w)
		}
	}
}
