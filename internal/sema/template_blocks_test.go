package sema

import (
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"

	"github.com/goralang/Gora/internal/diag"
	"github.com/goralang/Gora/internal/parser"
)

func TestStaticTemplateBlocks(t *testing.T) {
	s, err := analyze(`layout base => "{{if .show}}<ul>{{content}}</ul>{{else}}hidden{{end}}"
component row => "<li>{{if .mark}}{{.prefix}}{{end}}{{.label}}</li>"
component rows => "{{range .list}}{{component row mark=.bold prefix=.name label=.}}{{else}}{{.name}} empty{{end}}"
view page layout base => "{{component rows list=.items bold=.flag name=.title}}"
view bits => "{{range .flags}}{{if .}}Y{{else}}N{{end}}{{end}}"
app 1 {
 GET "/" => {ret 200 view page,{show:true,flag:true,title:"*",items:["<&",2,true,none]}}
 GET "/empty" => {ret 200 view page,{show:true,flag:false,title:"X",items:[]}}
 GET "/off" => {ret 200 view page,{show:false,flag:false,title:"X",items:[1]}}
 GET "/bits" => {ret 200 view bits,{flags:[true,false,true]}}
}`)
	if err != nil {
		t.Fatal(err)
	}
	if len(s.Pages) != 0 {
		t.Fatal("static page requires runtime templates")
	}
	for i, want := range []string{"<ul><li>*&lt;&amp;</li><li>*2</li><li>*true</li><li>*none</li></ul>", "<ul>X empty</ul>", "hidden", "YNY"} {
		if got := *s.Routes[i].HTML; got != want {
			t.Errorf("route %d: %q, want %q", i, got, want)
		}
	}
}

func TestTemplateBlockErrors(t *testing.T) {
	for _, tc := range []struct{ code, body, fields string }{
		{"E046", "{{if .x | html}}x{{end}}", ""},
		{"E046", "{{range $v := .xs}}{{.}}{{end}}", ""},
		{"E046", "{{range .xs}}{{$.title}}{{end}}", ""},
		{"E046", `{{if .x}}<a href="{{else}}text{{end}}`, ""},
		{"E067", "{{if .x}}unclosed", ""},
		{"E067", "{{else}}", ""},
		{"E067", "{{end}}", ""},
		{"E067", "{{range .xs}}{{else}}{{else}}{{end}}", ""},
		{"E067", strings.Repeat("{{if .x}}", 33) + strings.Repeat("{{end}}", 33), ""},
		{"E068", "{{.}}", ""},
		{"E068", "{{range .xs}}{{else}}{{.}}{{end}}", ""},
		{"E068", "{{range .xs}}{{range .ys}}{{end}}{{end}}", ""},
		{"E068", "{{if .}}x{{end}}", ""},
		{"E069", "{{.x}}{{range .x}}{{end}}", ""},
		{"E069", "{{range .x}}{{end}}{{if .x}}{{end}}", ""},
		{"E047", "{{if .x}}{{.hidden}}{{end}}", "x:false"},
		{"E047", "{{range .xs}}{{.missing}}{{end}}", "xs:[]"},
		{"E014", "{{if .x}}yes{{end}}", `x:"yes"`},
		{"E014", "{{if .x}}yes{{end}}", "x:none"},
		{"E014", "{{range .xs}}{{.}}{{end}}", "xs:3"},
		{"E014", "{{range .xs}}{{if .}}yes{{end}}{{end}}", "xs:[true,1]"},
		{"E014", "{{range .xs}}{{.}}{{end}}", "xs:[[1]]"},
	} {
		src := `view page=>` + strconv.Quote(tc.body) + ` app 1 {GET "/" => {ret 200 view page,{` + tc.fields + `}}}`
		if _, err := analyze(src); err == nil || !strings.HasPrefix(err.Error(), tc.code+" ") {
			t.Errorf("%s: %v, want %s", src, err, tc.code)
		}
	}
	const app = ` app 1 {GET "/" => {ret 200 {}}}`
	for _, tc := range []struct{ code, src string }{
		{"E067", `component unclosed=>"{{if .x}}" view v=>"{{component unclosed}}{{end}}"`},
		{"E068", `component a=>"{{.x}}" view v=>"{{component a x=.}}"`},
		{"E068", `component a=>"{{range .ys}}{{end}}" view v=>"{{range .xs}}{{component a}}{{end}}"`},
		{"E069", `component a=>"{{range .ys}}{{end}}" view v=>"{{.xs}}{{component a ys=.xs}}"`},
	} {
		checkViews(t, t.TempDir(), tc.src+app, tc.code)
	}
}

func TestTemplateBlockLocations(t *testing.T) {
	dir := t.TempDir()
	const src = `component lines => file "lines.html"
view page => "{{component lines}}"
app 1 {GET "/" => {ret 200 {}}}`
	for _, tc := range []struct{ body, code string }{
		{"{{if .ok}}", "E067"},
		{"{{.}}", "E068"},
		{"{{range .title}}{{end}}", "E069"},
	} {
		if err := os.WriteFile(filepath.Join(dir, "lines.html"), []byte("{{.title}}\n中文"+tc.body), 0600); err != nil {
			t.Fatal(err)
		}
		tree, err := parser.Parse(src)
		if err != nil {
			t.Fatal(err)
		}
		_, err = CheckDir(tree, dir)
		d, ok := err.(*diag.Error)
		if !ok || d.Code != tc.code {
			t.Fatal(err)
		}
		for _, lang := range []string{"en", "zh"} {
			msg := d.Render("main.gr", src, lang)
			if !strings.Contains(msg, "lines.html:2:3") || !strings.Contains(msg, "main.gr:1:") {
				t.Fatal(msg)
			}
		}
	}
}

func TestListScopesAndOffsets(t *testing.T) {
	const text = "标题{{range .values}}{{if .show}}{{.title}}{{.}}{{end}}{{else}}{{.empty}}{{end}}"
	page := pageTemplate{index: map[string]int{}}
	if _, err := page.preparePattern(text, true, func(_ int, code string) error { return problem(code, 0, "") }); err != nil {
		t.Fatal(err)
	}
	if page.Pattern != "标题{{range .values}}{{if $.show}}{{$.title}}{{.}}{{end}}{{else}}{{.empty}}{{end}}" {
		t.Fatal(page.Pattern)
	}
	for _, marker := range []string{"show", "title", "{{.}}", "empty"} {
		if got := page.sourceOffset(text, strings.Index(page.Pattern, marker)); got != strings.Index(text, marker) {
			t.Fatalf("%s offset: %d", marker, got)
		}
	}
}

func TestListWorkBudget(t *testing.T) {
	// Repeated loops with empty bodies must still consume work.
	src := `view page=>"` + strings.Repeat("{{range .items}}{{end}}", 101) + `"
app 1 {GET "/" => {ret 200 view page,{items:split("` + strings.Repeat("x", 10000) + `","")}}}`
	checkViews(t, t.TempDir(), src, "E018")
}
