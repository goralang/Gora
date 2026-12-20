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
	text := strings.Repeat("{{.x}}", 300)
	data := strings.Repeat("&", 12000)
	for _, src := range []string{
		`app 1 {GET "/" => {ret 200 html "` + text + `", {x:"` + data + `"}}}`,
		`view page => "` + text + `" app 1 {GET "/" => {ret 200 view page, {x:"` + data + `"}}}`,
	} {
		if _, err := analyze(src); err == nil || !strings.Contains(err.Error(), "E018") {
			t.Fatalf("expected E018, got %v", err)
		}
	}
}

func TestViewResolution(t *testing.T) {
	svc, err := analyze(`
view card => "<p title=\"{{.title}}\">{{.title}}</p>"
view empty => ""
card() => "<&"
app 80 {
    GET "/" => { ret 200 view card, { title: card() } }
    GET "/empty" => { ret 404 view empty }
    GET "/a/:x" (req) => { ret 200 view card, { title: req.x } }
    GET "/b/:y" (req) => {
        ok(req.y) ? {
            ok(y) => ret 201 view card, { title: y }
            err(reason) => ret 500 view card, { title: reason }
        }
    }
}`)
	if err != nil {
		t.Fatal(err)
	}
	if len(svc.Pages) != 1 || svc.Pages[0].Literal != svc.Source.Views[0].HTML {
		t.Fatalf("expected one shared template: %v", svc.Pages)
	}
	for i, want := range []string{`<p title="&lt;&amp;">&lt;&amp;</p>`, ""} {
		if got := svc.Routes[i].HTML; got == nil || *got != want {
			t.Errorf("route %d: %v", i, svc.Routes[i])
		}
	}
	if svc.Routes[1].Status != 404 {
		t.Fatal(svc.Routes[1])
	}
}

func TestViewDiagnostics(t *testing.T) {
	// Mark the expected diagnostic position, including calls in dead branches.
	for _, tc := range []struct{ code, src string }{
		{"E012", `view a => "" view |a => "" app 1 {GET "/" => {ret 200 {}}}`},
		{"E053", `app 1 {GET "/" => {if true {ret 200 {}} ret 200 view |unknown}}`},
		{"E054", `view |a => "x" main()=>{}`},
		{"E046", `view a => |"{{.x | html}}" app 1 {GET "/" => {ret 200 {}}}`},
		{"E046", `view a => |"<b title=\"{{.x}}" app 1 {GET "/" => {ret 200 {}}}`},
		{"E047", `view a => "{{.name}}" app 1 {GET "/" => {ret 200 view |a}}`},
		{"E047", `view a => "{{.name}}" app 1 {GET "/" => {ret 200 view a, {name: "中文", |more: 2}}}`},
		{"E014", `view a => "{{.name}}" app 1 {GET "/" => {ret 200 view a, {name: |[1]}}}`},
		{"E014", `view a => "{{.name}}" app 1 {GET "/" => {ret 200 view a, {name: |{x:1}}}}`},
		{"E011", `view a => "{{.name}}" app 1 {GET "/" => {ret 200 view a, {name: |missing}}}`},
	} {
		before, after, _ := strings.Cut(tc.src, "|")
		_, err := analyze(before + after)
		d, ok := err.(*diag.Error)
		if !ok || d.Code != tc.code || d.Offset != len(before) {
			t.Errorf("%s: got %#v, want %s at %d", tc.src, err, tc.code, len(before))
			continue
		}
		en := d.Render("a.gr", before+after, "en")
		zh := d.Render("a.gr", before+after, "zh")
		if en == zh || strings.Fields(en)[1] != strings.Fields(zh)[1] {
			t.Errorf("inconsistent translations: %s / %s", en, zh)
		}
	}
}
