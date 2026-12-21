package codegen

import (
	"bytes"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"

	"github.com/goralang/Gora/internal/lower"
	"github.com/goralang/Gora/internal/parser"
	"github.com/goralang/Gora/internal/sema"
)

// The same HTTP contract must hold for v0.2 inline pages and named views.
// "view" was already legal as both a function and a variable name.
func TestInlineGreeting(t *testing.T) {
	testService(t, `
view() => ({ ok: true })
app 8080 {
    GET "/" => { ret 200 html "<h1>你好，{{.name}}</h1>", { name: "Gora" } }
    GET "/hello/:name" (req) => { ret 200 html "<h1>你好，{{.name}}</h1>", { name: req.name } }
    GET "/hi/:name" (req) => { ret 201 html "<h1>你好，{{.name}}</h1>", { name: req.name } }
    GET "/function" => { ret 200 view() }
    GET "/variable" => { let view = { ok: true } ret 200 view }
}`, "greeting_test.go")
}

func TestNamedGreeting(t *testing.T) {
	const source = `
view greeting => "<h1>你好，{{.name}}</h1>"
view() => ({ ok: true })
app 8080 {
    GET "/" => { ret 200 view greeting, { name: "Gora" } }
    GET "/hello/:name" (req) => { ret 200 view greeting, { name: req.name } }
    GET "/hi/:name" (req) => { ret 201 view greeting, { name: req.name } }
    GET "/function" => { ret 200 view() }
    GET "/variable" => { let view = { ok: true } ret 200 view }
}`
	testService(t, source, "greeting_test.go")
	dir := t.TempDir()
	if err := os.WriteFile(filepath.Join(dir, "hello.html"), []byte("<h1>你好，{{.name}}</h1>"), 0600); err != nil {
		t.Fatal(err)
	}
	external := strings.Replace(source, `"<h1>你好，{{.name}}</h1>"`, `file "hello.html"`, 1)
	testServiceDir(t, external, "greeting_test.go", dir)
	composed := strings.Replace(source, `view greeting => "<h1>你好，{{.name}}</h1>"`, `layout frame => "<h1>{{content}}</h1>"
component hello => "你好，{{.person}}"
view greeting layout frame => "{{component hello person=.name}}"`, 1)
	testService(t, composed, "greeting_test.go")
}

func TestViewLimits(t *testing.T) {
	source := `
view repeat => "` + strings.Repeat("{{.x}}", 300) + `"
view link => "<a href=\"{{.x}}\">{{.x}}</a>"
view fixed => "<!--original-->"
app 8080 {
    POST "/repeat" (req) => { ret 200 view repeat, { x: req.json.text } }
    GET "/link" => {
        let ch = chan()
        go { ch <- "javascript:alert(1)" }
        ret 200 view link, { x: <-ch }
    }
    GET "/fixed" (req) => { ret 202 view fixed }
}`
	testService(t, source, "view_limits_test.go")
	// An action in a different file/fragment must inherit the surrounding URL context.
	composed := strings.Replace(source, `view link => "<a href=\"{{.x}}\">{{.x}}</a>"`,
		`component field => "{{.value}}"
layout anchor => "<a href=\"{{component field value=.x}}\">{{content}}</a>"
view link layout anchor => "{{component field value=.x}}"`, 1)
	testService(t, composed, "view_limits_test.go")

	dir := t.TempDir()
	for _, file := range []struct{ name, text string }{
		{"repeat.html", strings.Repeat("{{.x}}", 300)},
		{"link.html", `<a href="{{.x}}">{{.x}}</a>`},
		{"fixed.html", "<!--original-->"},
	} {
		if err := os.WriteFile(filepath.Join(dir, file.name), []byte(file.text), 0600); err != nil {
			t.Fatal(err)
		}
		source = strings.Replace(source, strconv.Quote(file.text), "file "+strconv.Quote(file.name), 1)
	}
	testServiceDir(t, source, "view_limits_test.go", dir)
}

func TestTemplateBlocks(t *testing.T) {
	testService(t, `
layout frame => "{{if .enabled}}<ul>{{content}}</ul>{{else}}off{{end}}"
component row => "<li>{{.prefix}}:<a href=\"{{.label}}\">{{.label}}</a></li>"
component list => "{{range .values}}{{component row label=. prefix=.heading}}{{else}}{{.heading}} empty{{end}}"
view listing layout frame => "{{component list values=.items heading=.title}}"
component bit => "{{if .flag}}Y{{else}}N{{end}}"
view flags => "{{range .items}}{{component bit flag=.}}{{end}}"
view limit => "ok`+strings.Repeat("{{range .items}}{{end}}", 101)+`"
app 1 {
 POST "/list" (req) => {ret 200 view listing,{enabled:req.json.show,items:req.json.items,title:req.json.title}}
 POST "/flags" (req) => {ret 200 view flags,{items:req.json.values}}
 POST "/limit" (req) => {ret 200 view limit,{items:req.json.items}}
}`, "blocks_test.go")
}

func TestStaticViewNeedsNoRuntime(t *testing.T) {
	tree, err := parser.Parse(`
view page => "<p>{{.x}}</p>"
app 80 {
    GET "/" => {ret 200 view page, {x:"<&"}}
    GET "/other" => {ret 200 view page, {x:"Gora"}}
}`)
	if err != nil {
		t.Fatal(err)
	}
	svc, err := sema.Check(tree)
	if err != nil {
		t.Fatal(err)
	}
	program, err := lower.Program(svc)
	if err != nil {
		t.Fatal(err)
	}
	code, err := Generate(program)
	if err != nil {
		t.Fatal(err)
	}
	if len(svc.Pages) != 0 || bytes.Contains(code, []byte("html/template")) ||
		!bytes.Contains(code, []byte("<p>&lt;&amp;</p>")) || !bytes.Contains(code, []byte("<p>Gora</p>")) {
		t.Fatalf("expected pre-rendered responses: %s", code)
	}
}
