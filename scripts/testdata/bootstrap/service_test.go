package main

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"strings"
	"testing"
)

type probe struct {
	method, path, input string
	status              int
}

func TestService(t *testing.T) {
	cases := map[string][]probe{
		"main":        {{"GET", "/ping", "", 200}},
		"expressions": {{"GET", "/", "", 200}, {"GET", "/sum", "", 200}},
		"functions":   {{"GET", "/score", "", 200}, {"GET", "/missing", "", 404}},
		"results":     {{"GET", "/user/1", "", 200}, {"GET", "/user/2", "", 404}},
		"text":        {{"GET", "/sample", "", 200}, {"POST", "/token", "{\"text\":\" hello \"}", 200}},
		"channels":    {{"GET", "/numbers", "", 200}, {"GET", "/stream", "", 200}, {"POST", "/sum", "{\"numbers\":[1,3,9]}", 200}, {"POST", "/sum", "{\"numbers\":[]}", 200}},
		"site": {
			{"GET", "/", "", 200}, {"GET", "/hello/%3Ci%3E%26", "", 200},
			{"GET", "/articles", "", 200}, {"GET", "/articles/layouts", "", 200}, {"GET", "/articles/components", "", 200}, {"GET", "/articles/unknown", "", 404},
			{"POST", "/preview", "{\"title\":\"<b>\",\"body\":\"&\",\"showTags\":true,\"tags\":[]}", 200},
			{"POST", "/preview", "{\"title\":\"ok\",\"body\":\"text\",\"showTags\":true,\"tags\":[\"<x>\"]}", 200},
			{"POST", "/preview", "{\"title\":\"ok\",\"body\":\"text\",\"showTags\":1,\"tags\":[]}", 500},
			{"GET", "/assets/site.css", "", 200}, {"GET", "/assets/missing", "", 404}, {"GET", "/assets/.secret", "", 404},
			{"GET", "/api/ping", "", 200}, {"OPTIONS", "/api/echo", "", 204}, {"OPTIONS", "/missing", "", 403},
		},
		"fold":  {{"GET", "/", "", 200}, {"GET", "/html", "", 201}},
		"asset": {{"GET", "/data/sub/file.bin", "", 200}, {"GET", "/data/.secret", "", 404}},
	}
	name := os.Getenv("GORA_CASE")
	if len(cases[name]) == 0 {
		t.Fatal("missing service fixture", name)
	}
	mux := routes()
	var responses []any
	for _, p := range cases[name] {
		r := httptest.NewRequest(p.method, p.path, strings.NewReader(p.input))
		r.Header.Set("Origin", "http://localhost:5173")
		if p.method == "OPTIONS" {
			r.Header.Set("Access-Control-Request-Method", "POST")
			r.Header.Set("Access-Control-Request-Headers", "content-type")
		}
		w := httptest.NewRecorder()
		mux.ServeHTTP(w, r)
		if w.Code != p.status {
			t.Fatalf("%s %s: got %d %q", p.method, p.path, w.Code, w.Body)
		}
		if p.path == "/hello/%3Ci%3E%26" && !strings.Contains(w.Body.String(), "&lt;i&gt;&amp;") {
			t.Fatal("unescaped name")
		}
		if p.path == "/data/sub/file.bin" && w.Body.String() != "\x00\xff\x01" {
			t.Fatal("corrupted asset")
		}
		if name == "site" && p.method != "OPTIONS" && w.Header().Get("Access-Control-Allow-Origin") == "" {
			t.Fatal("missing CORS header")
		}
		responses = append(responses, []any{p.method, p.path, w.Code, http.Header(w.Header()), w.Body.Bytes()})
	}
	b, err := json.Marshal(responses)
	if err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile("responses.json", b, 0600); err != nil {
		t.Fatal(err)
	}
}
