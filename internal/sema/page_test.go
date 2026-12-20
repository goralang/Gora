package sema

import (
	"strings"
	"testing"

	"github.com/goralang/Gora/internal/diag"
)

func TestStaticHTML(t *testing.T) {
	svc, err := analyze(`
    html() => ({ original: true })
    app 8080 {
        GET "/" => {ret 201 html "<p>{{.x}} {{.x}} {{.n}}</p>", { x: "<&", n: 7 }}
        GET "/empty" => {ret 200 html ""}
        GET "/json" => {ret 200 html()}
        GET "/old" => {let html = { old: true } ret 200 html}
    }`)
	if err != nil {
		t.Fatal(err)
	}
	if len(svc.Pages) != 0 || svc.Routes[0].Status != 201 || svc.Routes[0].HTML == nil || *svc.Routes[0].HTML != "<p>&lt;&amp; &lt;&amp; 7</p>" ||
		svc.Routes[1].HTML == nil || *svc.Routes[1].HTML != "" || svc.Routes[2].Body["original"] != true || svc.Routes[3].Body["old"] != true {
		t.Fatalf("unexpected routes: %+v", svc)
	}
}

func TestHTMLDiagnostics(t *testing.T) {
	for _, tc := range []struct{ stmt, code string }{
		{`ret 204 html "x"`, "E008"},
		{`ret 200 "<b>raw</b>"`, "E028"},
		{`ret 200 html "{{.missing}}"`, "E047"},
		{`ret 200 html "x", { extra: 1 }`, "E047"},
		{`ret 200 html "{{.x}}", { x: [1] }`, "E014"},
		{`ret 200 html "{{.x}}", { x: bad }`, "E011"},
		{`ret 200 html "{{.x | html}}", { x: req.id }`, "E046"},
		{`ret 200 html "{{if .x}}"`, "E046"},
		{`ret 200 html "<a href=\"{{.x}}", { x: req.id }`, "E046"},
		{`ret 200 html "<h1>" + req.id + "</h1>"`, "E005"},
	} {
		src := `app 1 { GET "/:id" (req) => { ` + tc.stmt + ` } }`
		_, err := analyze(src)
		if d, ok := err.(*diag.Error); !ok || d.Code != tc.code {
			t.Errorf("%s: got %v, want %s", tc.stmt, err, tc.code)
		}
	}
}

func TestHTMLBudget(t *testing.T) {
	src := `app 1 {GET "/" => {ret 200 html "` + strings.Repeat("{{.x}}", 300) + `", {x:"` + strings.Repeat("&", 12000) + `"}}}`
	if _, err := analyze(src); err == nil || !strings.Contains(err.Error(), "E018") {
		t.Fatalf("expected E018, got %v", err)
	}
}
