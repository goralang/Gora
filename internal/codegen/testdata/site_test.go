package main

import (
	"net/http/httptest"
	"strings"
	"testing"
)

func TestSite(t *testing.T) {
	mux := routes()
	var home string
	for _, tc := range []struct {
		path        string
		status      int
		title, body string
	}{
		{"/", 200, "Gora", "<h1>你好，Gora</h1>"},
		{"/hello/%3Cb%3E%26%22%27", 200, "Gora", "<h1>你好，&lt;b&gt;&amp;&#34;&#39;</h1>"},
		{"/hello/Gora", 200, "Gora", "<h1>你好，Gora</h1>"},
		{"/articles", 200, "文章", `<a href="/articles/layouts">共享布局</a>`},
		{"/articles/layouts", 200, "共享布局", "<h1>共享布局</h1>"},
		{"/articles/components", 200, "复用组件", "<h1>复用组件</h1>"},
		{"/articles/unknown", 404, "文章不存在", "<h1>没有找到这篇文章</h1>"},
	} {
		w := httptest.NewRecorder()
		mux.ServeHTTP(w, httptest.NewRequest("GET", tc.path, nil))
		body := w.Body.String()
		if w.Code != tc.status || w.Header().Get("Content-Type") != "text/html; charset=utf-8" || strings.Contains(body, "{{") {
			t.Errorf("%s: %d %v %q", tc.path, w.Code, w.Header(), body)
		}
		for _, part := range []string{tc.body, "<title>" + tc.title + "</title>", `href="/assets/site.css"`, "<nav ", "<main>", "<footer>goralang"} {
			if strings.Count(body, part) != 1 {
				t.Errorf("%s: expected one %q in %s", tc.path, part, body)
			}
		}
		switch tc.path {
		case "/":
			home = body
		case "/hello/Gora":
			if home != body {
				t.Error("static and dynamic greeting differ")
			}
		case "/articles":
			if !strings.Contains(body, `<a href="/articles/components">复用组件</a>`) {
				t.Error("second card missing")
			}
		}
	}
	w := httptest.NewRecorder()
	mux.ServeHTTP(w, httptest.NewRequest("GET", "/api/ping", nil))
	if w.Code != 200 || w.Header().Get("Content-Type") != "application/json; charset=utf-8" || w.Body.String() != `{"status":"ok"}` {
		t.Fatal(w)
	}
}

func TestArticlePreview(t *testing.T) {
	mux := routes()
	for _, tc := range []struct{ show, tags, want string }{
		{"true", `["<x>","HTML"]`, `<li>&lt;x&gt;</li><li>HTML</li>`},
		{"true", "[]", "<li>暂无标签</li>"},
		{"false", `["hidden"]`, ""},
	} {
		input := `{"title":"<Title>", "body":"A & B", "showTags":` + tc.show + `,"tags":` + tc.tags + `}`
		w := httptest.NewRecorder()
		mux.ServeHTTP(w, httptest.NewRequest("POST", "/preview", strings.NewReader(input)))
		body := w.Body.String()
		if w.Code != 200 || !strings.Contains(body, "<title>&lt;Title&gt;</title>") || !strings.Contains(body, "A &amp; B") ||
			!strings.Contains(body, tc.want) || strings.Contains(body, `class="tags"`) != (tc.show == "true") || strings.Contains(body, "hidden") {
			t.Errorf("preview %s: %d %s", input, w.Code, body)
		}
	}
}

func TestAssets(t *testing.T) {
	mux := routes()
	request := func(method, path string) *httptest.ResponseRecorder {
		w := httptest.NewRecorder()
		mux.ServeHTTP(w, httptest.NewRequest(method, path, nil))
		return w
	}
	css := request("GET", "/assets/site.css?v=1")
	if css.Code != 200 || !strings.HasPrefix(css.Header().Get("Content-Type"), "text/css") || !strings.Contains(css.Body.String(), "color-scheme:") {
		t.Fatalf("stylesheet: %d %v %q", css.Code, css.Header(), css.Body.String())
	}
	if w := request("HEAD", "/assets/site.css"); w.Code != 200 || w.Body.Len() != 0 || w.Header().Get("Content-Length") == "" {
		t.Fatalf("HEAD: %v", w)
	}
	if w := request("POST", "/assets/site.css"); w.Code != 405 {
		t.Fatalf("POST: %v", w)
	}
	for _, path := range []string{"/views/greeting.html", "/views/layouts/base.html", "/views/components/nav.html", "/assets/", "/assets/missing.css", "/assets/%2e%2e/site.gr", "/assets/..%2fsite.gr", "/assets/%252e%252e%252fsite.gr", "/assets/..%5Csite.gr", "/assets/.env", "/assets2/site.css"} {
		if w := request("GET", path); w.Code != 404 {
			t.Errorf("%s: got %d", path, w.Code)
		}
	}
	// ServeMux may canonicalize literal dot segments before dispatching.
	w := request("GET", "/assets/../site.gr")
	if w.Code == 301 || w.Code == 307 {
		if w.Header().Get("Location") != "/site.gr" {
			t.Fatalf("redirect: %v", w.Header())
		}
		w = request("GET", "/site.gr")
	}
	if w.Code != 404 {
		t.Errorf("dot segments: %d", w.Code)
	}
	r := httptest.NewRequest("GET", "/assets/site.css", nil)
	r.Header.Set("Range", "bytes=0-4")
	w = httptest.NewRecorder()
	mux.ServeHTTP(w, r)
	if w.Code != 206 || w.Body.String() != ":root" || w.Header().Get("X-Content-Type-Options") != "nosniff" {
		t.Fatalf("range: %v", w)
	}
}

func TestSiteCORS(t *testing.T) {
	const origin = "http://localhost:5173"
	mux := routes()
	for _, tc := range []struct {
		method, path, source, body string
		status                     int
		allow                      bool
	}{
		{"GET", "/api/ping", origin, "", 200, true},
		{"GET", "/hello/Gora", origin, "", 200, true},
		{"GET", "/assets/site.css", origin, "", 200, true},
		{"POST", "/api/echo", origin, `{"x":1}`, 200, true},
		{"POST", "/api/echo", origin, "bad", 400, true},
		{"GET", "/api/ping", "", "", 200, false},
		{"GET", "/api/ping", "https://localhost:5173", "", 200, false},
		{"GET", "/api/ping", "http://localhost:51730", "", 200, false},
		{"GET", "/api/ping", "null", "", 200, false},
		{"OPTIONS", "/api/ping", "", "", 405, false},
	} {
		r := httptest.NewRequest(tc.method, tc.path, strings.NewReader(tc.body))
		if tc.source != "" {
			r.Header.Set("Origin", tc.source)
		}
		w := httptest.NewRecorder()
		mux.ServeHTTP(w, r)
		want := ""
		if tc.allow {
			want = origin
		}
		h := w.Header()
		if w.Code != tc.status || h.Get("Access-Control-Allow-Origin") != want ||
			h.Get("Access-Control-Allow-Credentials") != "" || h.Get("Vary") != "Origin" ||
			h.Get("Access-Control-Allow-Methods") != "" {
			t.Errorf("%+v: %d %v", tc, w.Code, h)
		}
	}
}

func TestPreflight(t *testing.T) {
	const origin = "http://localhost:5173"
	mux := routes()
	for _, tc := range []struct {
		path, method, source, headers string
		status                        int
	}{
		{"/api/echo", "POST", origin, "content-type", 204},
		{"/assets/site.css", "HEAD", origin, "", 204},
		{"/hello/A", "GET", origin, "", 204},
		{"/api/ping", "POST", origin, "", 403},
		{"/missing", "GET", origin, "", 403},
		{"/api/echo", "PUT", origin, "", 403},
		{"/api/echo", "POST", "https://other.test", "Content-Type", 403},
		{"/api/echo", "POST", origin, "Content-Type, X-Other", 403},
		{"/api/echo", "POST", origin, "Authorization", 403},
	} {
		r := httptest.NewRequest("OPTIONS", tc.path, nil)
		r.Header.Set("Origin", tc.source)
		r.Header.Set("Access-Control-Request-Method", tc.method)
		if tc.headers != "" {
			r.Header.Set("Access-Control-Request-Headers", tc.headers)
		}
		w := httptest.NewRecorder()
		mux.ServeHTTP(w, r)
		h := w.Header()
		want, method, headers := "", "", ""
		if tc.status == 204 {
			want, method = origin, tc.method
			if tc.headers != "" {
				headers = "Content-Type"
			}
		}
		if w.Code != tc.status || w.Body.Len() != 0 ||
			h.Get("Access-Control-Allow-Origin") != want || h.Get("Access-Control-Allow-Methods") != method ||
			h.Get("Access-Control-Allow-Headers") != headers || h.Get("Access-Control-Allow-Credentials") != "" ||
			strings.Join(h.Values("Vary"), ",") != "Origin,Access-Control-Request-Method,Access-Control-Request-Headers" {
			t.Errorf("%+v: %v", tc, w)
		}
	}
	for _, key := range []string{"Origin", "Access-Control-Request-Method", "Access-Control-Request-Headers"} {
		r := httptest.NewRequest("OPTIONS", "/api/echo", nil)
		r.Header.Set("Origin", origin)
		r.Header.Set("Access-Control-Request-Method", "POST")
		r.Header.Set("Access-Control-Request-Headers", "Content-Type")
		r.Header.Add(key, "extra")
		w := httptest.NewRecorder()
		mux.ServeHTTP(w, r)
		if w.Code != 403 || w.Header().Get("Access-Control-Allow-Origin") != "" {
			t.Errorf("duplicate %s: %v", key, w)
		}
	}
}
