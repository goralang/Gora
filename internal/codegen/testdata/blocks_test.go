package main

import (
	"fmt"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
)

func TestTemplateBlocks(t *testing.T) {
	mux := routes()
	const html = "text/html"
	const json = "application/json"
	const failed = `{"error":"internal server error"}`
	check := func(path, input string, status int, mime, body string) {
		t.Helper()
		w := httptest.NewRecorder()
		mux.ServeHTTP(w, httptest.NewRequest("POST", path, strings.NewReader(input)))
		if w.Code != status || w.Header().Get("Content-Type") != mime+"; charset=utf-8" || w.Body.String() != body {
			t.Errorf("%s: %d %v %.200q, want %d %s %.200q", path, w.Code, w.Header(), w.Body.String(), status, mime, body)
		}
	}
	check("/list", `{"show":true,"items":["<b>&","javascript:alert(1)",7,true],"title":"X&"}`, 200, html,
		`<ul><li>X&amp;:<a href="%3cb%3e&amp;">&lt;b&gt;&amp;</a></li><li>X&amp;:<a href="#ZgotmplZ">javascript:alert(1)</a></li><li>X&amp;:<a href="7">7</a></li><li>X&amp;:<a href="true">true</a></li></ul>`)
	check("/list", `{"show":true,"items":[],"title":"X"}`, 200, html, "<ul>X empty</ul>")
	check("/list", `{"show":false,"items":["x"],"title":"T"}`, 200, html, "off")
	check("/list", `{"show":"true","items":[],"title":"T"}`, 500, json, failed)
	check("/list", `{"show":false,"items":"bad","title":"T"}`, 500, json, failed)
	check("/list", `{"show":true,"items":[{}],"title":"T"}`, 400, json, `{"error":"invalid JSON object or field"}`)
	check("/flags", `{"values":[true,false,true]}`, 200, html, "YNY")
	check("/flags", `{"values":[true,1]}`, 500, json, failed)
	check("/limit", `{"items":[`+strings.Repeat("1,", 10000)+`1]}`, 500, json, failed)
	check("/limit", `{"items":[]}`, 200, html, "ok")
	check("/flags", `{"values":[]}`, 200, html, "")
	check("/list", `{"show":true,"items":["{{end}}"],"title":"T"}`, 200, html, `<ul><li>T:<a href="%7b%7bend%7d%7d">{{end}}</a></li></ul>`)
	var wg sync.WaitGroup
	for i := 0; i < 20; i++ {
		wg.Add(1)
		go func(n int) {
			defer wg.Done()
			x := fmt.Sprint(n)
			check("/list", `{"show":true,"items":[`+x+`],"title":"`+x+`"}`, 200, html, `<ul><li>`+x+`:<a href="`+x+`">`+x+`</a></li></ul>`)
		}(i)
	}
	wg.Wait()
}
