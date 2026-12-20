package sema

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/goralang/Gora/internal/diag"
	"github.com/goralang/Gora/internal/parser"
)

func TestComposedViews(t *testing.T) {
	src := `
view list layout base => "{{component row text=.one}}{{component row text=.two}}"
layout base => "<title>{{.title}}</title><main>{{content}}</main>{{component foot}}"
component foot => "<footer>{{.title}}</footer>"
component row => "<p>{{component label value=.text}}</p>"
component label => "<b>{{.value}}</b>"
layout() => "Book"
component() => "First"
app 1 {
 GET "/" => { let layout=layout() let component=component() ret 200 view list, {title:layout, one:component, two:"<&"} }
 GET "/:x" (r) => {ret 200 view list, {title:"Page", one:r.x, two:r.x}}
}`
	s, err := analyze(src)
	if err != nil {
		t.Fatal(err)
	}
	want := "<title>Book</title><main><p><b>First</b></p><p><b>&lt;&amp;</b></p></main><footer>Book</footer>"
	if len(s.Pages) != 1 || s.Routes[0].HTML == nil || *s.Routes[0].HTML != want {
		t.Fatalf("unexpected result: %+v", s)
	}
}

func TestCompositionErrors(t *testing.T) {
	const app = ` app 1 {GET "/" => {ret 200 {}}}`
	for _, tc := range []struct{ code, src string }{
		{"E012", `layout a=>"{{content}}" component a=>""` + app},
		{"E054", `component a=>"ok" main()=>{}`},
		{"E060", `view x layout unknown=>""` + app},
		{"E060", `component a=>"" view x layout a=>""` + app},
		{"E061", `view x=>"{{component missing}}"` + app},
		{"E061", `view x=>"" component a=>"{{component x}}"` + app},
		{"E062", `layout a=>""` + app},
		{"E062", `layout a=>"{{content}}{{content}}"` + app},
		{"E062", `view x=>"{{content}}"` + app},
		{"E062", `component a=>"{{content}}"` + app},
		{"E063", `component a=>"{{component a}}"` + app},
		{"E063", `component a=>"{{component b}}" component b=>"{{component a}}"` + app},
		{"E064", `view x=>"{{component .name}}"` + app},
		{"E064", `component a=>"{{.x}}" view x=>"{{component a x=.one x=.two}}"` + app},
		{"E064", `component a=>"{{.x}}" view x=>"{{component a x=fn()}}"` + app},
		{"E065", `component a=>"{{.x}}{{.y}}" view x=>"{{component a x=.value}}"` + app},
		{"E065", `component a=>"{{.x}}" view x=>"{{component a x=.value y=.other}}"` + app},
		{"E046", `component a=>"{" component b=>"{.value}}" view x=>"{{component a}}{{component b}}"` + app},
		{"E046", `app 1 {GET "/" => {ret 200 html "{{component a}}"}}`},
		{"E046", `component a=>"<a href=\"{{.x}}"` + app},
		{"E047", `layout l=>"{{.title}}{{content}}" view x layout l=>"" app 1 {GET "/" => {ret 200 view x}}`},
		{"E047", `component a=>"{{.x}}" view x=>"{{component a x=.title}}" app 1 {GET "/" => {ret 200 view x,{title:"",x:""}}}`},
		{"E053", `component a=>"" app 1 {GET "/" => {ret 200 view a}}`},
	} {
		_, err := analyze(tc.src)
		if d, ok := err.(*diag.Error); !ok || d.Code != tc.code {
			t.Errorf("%s: %v, want %s", tc.src, err, tc.code)
		}
	}
}

func TestCompositionLimits(t *testing.T) {
	const app = ` app 1 {GET "/" => {ret 200 {}}}`
	for _, tc := range []struct {
		depth, repeat int
		leaf, code    string
	}{
		{32, 1, "ok", ""}, {33, 1, "ok", "E066"}, {17, 2, "", "E066"}, {12, 2, strings.Repeat("x", 8193), "E066"},
	} {
		src := `view x=>"{{component c0}}" `
		for i := 1; i < tc.depth; i++ {
			src += fmt.Sprintf(`component c%d=>"%s" `, i-1, strings.Repeat(fmt.Sprintf("{{component c%d}}", i), tc.repeat))
		}
		checkViews(t, t.TempDir(), src+fmt.Sprintf(`component c%d=>"%s"`, tc.depth-1, tc.leaf)+app, tc.code)
	}
}

func TestLayoutFiles(t *testing.T) {
	dir := t.TempDir()
	write := func(name, body string) {
		t.Helper()
		if err := os.WriteFile(filepath.Join(dir, name), []byte(body), 0600); err != nil {
			t.Fatal(err)
		}
	}
	const source = `layout base => file "base.html"
component nav => file "nav.html"
view a layout base => file "body.html"
view b layout base => file "body.html"
view plain => file "body.html"
app 1 {
 GET "/" => {ret 200 view a, {text:"Hello"}}
 GET "/one/:x" (r) => {ret 200 view a, {text:r.x}}
 GET "/two/:x" (r) => {ret 200 view b, {text:r.x}}
 GET "/plain/:x" (r) => {ret 200 view plain, {text:r.x}}
}`
	write("base.html", "{{component nav}}<main>{{content}}</main>")
	write("body.html", "<b>{{.text}}</b>")
	for _, name := range []string{"A", "B"} {
		write("nav.html", "<nav>"+name+"</nav>")
		s := checkViews(t, dir, source, "")
		if got := *s.Routes[0].HTML; got != "<nav>"+name+"</nav><main><b>Hello</b></main>" || len(s.Pages) != 2 || len(s.viewFiles) != 3 {
			t.Fatalf("unexpected page %q or cache key", got)
		}
	}
	for _, tc := range []struct{ html, code string }{
		{"导航\n中文{{component missing}}", "E061"},
		{"导航\n中文{{component nav}}", "E063"},
		{"导航\n中文{{ .bad }}", "E046"},
	} {
		write("nav.html", tc.html)
		tree, err := parser.Parse(source)
		if err != nil {
			t.Fatal(err)
		}
		_, err = CheckDir(tree, dir)
		d, ok := err.(*diag.Error)
		if !ok || d.Code != tc.code {
			t.Fatal(err)
		}
		for _, lang := range []string{"zh", "en"} {
			msg := d.Render("main.gr", source, lang)
			if !strings.Contains(msg, "nav.html:2:3") || !strings.Contains(msg, "main.gr:2:") {
				t.Fatal(msg)
			}
		}
	}
}
