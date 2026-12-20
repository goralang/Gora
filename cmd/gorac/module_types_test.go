package main

import (
	"bytes"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
)

const records = `pub type Token { text: string, span: Span }
pub type Diagnostic { code: string, span: Span }
pub type Span { start: int, end: int }
type Private { value: int }
pub make_span(n) => Span(0,n)`

const scanner = `import m "../model.gr"
pub word(raw): result[m.Token, m.Diagnostic] => {
    let span=m.Span {end:byte_len(raw),start:0}
    if raw == "" { ret err(m.Diagnostic("empty",span)) }
    ret ok(m.Token(raw,span))
}`

func typedProject(t *testing.T, root, src string) string {
	t.Helper()
	moduleFile(t, root, "model.gr", records)
	moduleFile(t, root, "other.gr", records)
	moduleFile(t, root, "lib/scan.gr", scanner)
	return moduleFile(t, root, "main.gr", `import scan "lib/scan.gr"
import model "./model.gr"
import other "other.gr"
`+src)
}

func TestModuleTypes(t *testing.T) {
	root := t.TempDir()
	entry := typedProject(t, root, `type Span {start:int,end:int}
type Pair { a:model.Span, b:other.Span }
read_word(x):result[model.Token,model.Diagnostic]=>scan.word(x)
main()=>{
    let pair=Pair(model.make_span(1),other.Span{end:2,start:0})
    print(pair.a.end,pair.b.end,Span(0,3).end)
    loop x in ["中😀",""] {
        read_word(x) ? {
            ok(t)=>{print(t.text,t.span.end)}
            err(d)=>{print(d.code,d.span.end)}
        }
    }
}`)
	var out bytes.Buffer
	if run([]string{"run", entry}, &out, &out) != 0 || out.String() != "1 2 3\n中😀 7\nempty 0\n" {
		t.Fatal(out.String())
	}
	out.Reset()
	if run([]string{"emit", entry}, &out, &out) != 0 || strings.Contains(out.String(), root) || !strings.Contains(out.String(), `"model.gr.Token"`) {
		t.Fatal("expected canonical module identity in emitted code")
	}
}

func TestModuleTypeErrors(t *testing.T) {
	for _, tc := range []struct{ name, src, model, code, file, detail string }{
		{"success", `f(s):result[other.Token,model.Diagnostic]=>scan.word(s)`, "", "E075", "main.gr", "other.gr.Token"},
		{"failure", `f(s):result[model.Token,other.Diagnostic]=>scan.word(s)`, "", "E075", "main.gr", "other.gr.Diagnostic"},
		{"field", `f()=>model.Token("x",other.Span(0,1))`, "", "E071", "main.gr", "other.gr.Span"},
		{"unknown", `f()=>{scan.word("") ? { ok(t)=>ret t.text err(d)=>ret d.span.bad }}`, "", "E029", "main.gr", "bad"},
		{"private", `f()=>model.Private(1)`, "", "E085", "main.gr", "model.Private"},
		{"private literal", `f()=>model.Private{value:1}`, "", "E085", "main.gr", "model.Private"},
		{"private annotation", `type A{x:model.Private}`, "", "E085", "main.gr", "model.Private"},
		{"missing alias", `type A{x:missing.Span}`, "", "E082", "main.gr", "missing"},
		{"private field", "", strings.Replace(records, "pub type Span", "type Span", 1), "E086", "model.gr", "Span"},
		{"private success", "", records + ` pub f():result[Private,string]=>ok(Private(0))`, "E086", "model.gr", "Private"},
		{"private failure", "", records + ` pub f():result[int,Private]=>err(Private(0))`, "E086", "model.gr", "Private"},
		{"local cycle", "", records + ` type A{x:B} type B{y:A}`, "E072", "model.gr", "model.gr.A"},
		{"duplicate", "", records + ` Span()=>1`, "E012", "model.gr", "Span"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			root := t.TempDir()
			entry := typedProject(t, root, tc.src+" main()=>{}")
			if tc.model != "" {
				moduleFile(t, root, "model.gr", tc.model)
			}
			var out bytes.Buffer
			if run([]string{"check", entry}, &out, &out) != 1 || !strings.HasPrefix(out.String(), "["+tc.code+"] "+filepath.Join(root, tc.file)+":") || !strings.Contains(out.String(), tc.detail) {
				t.Fatal(out.String())
			}
			if tc.code == "E075" && !strings.Contains(out.String(), "model.gr.") {
				t.Fatal("missing actual module", out.String())
			}
		})
	}
}

// Exercise both precomputed and per-request code paths, including values
// whose nominal identity cannot be known until the handler runs.
func TestModuleHTTP(t *testing.T) {
	root := t.TempDir()
	entry := typedProject(t, root, `as_token(x)=>model.Token("x",x)
wrap(x):result[model.Span,string]=>ok(x)
app 80 {
    GET "/static" => {scan.word("中文") ? {ok(t)=>ret 200 t err(d)=>ret 400 d}}
    GET "/dynamic/:s" (r) => {scan.word(r.s) ? {ok(t)=>ret 200 t err(d)=>ret 400 d}}
    GET "/field" (r) => {ret 200 as_token(other.Span(0,1))}
    GET "/signature" (r) => {wrap(other.Span(0,1)) ? {ok(v)=>ret 200 v err(e)=>ret 400 {}}}
}`)
	var out bytes.Buffer
	if run([]string{"emit", entry}, &out, &out) != 0 {
		t.Fatal(out.String())
	}
	moduleFile(t, root, "main.go", out.String())
	moduleFile(t, root, "main_test.go", `package main
import ("testing";"net/http/httptest";"encoding/json")
func TestHTTP(t *testing.T){
    mux:=routes()
    for _,path:=range []string{"/static","/dynamic/中文","/field","/signature"} {
        w:=httptest.NewRecorder()
        mux.ServeHTTP(w,httptest.NewRequest("GET",path,nil))
        if path=="/field" || path=="/signature" {
            if w.Code!=500 {t.Fatalf("%s expected 500, got %d %s",path,w.Code,w.Body)}
            continue
        }
        var body struct{Text string; Span struct{End int}}
        if w.Code!=200 || json.Unmarshal(w.Body.Bytes(),&body)!=nil || body.Text!="中文" || body.Span.End!=6 {t.Fatalf("%s: %d %s",path,w.Code,w.Body)}
    }
}`)
	cmd := exec.Command("go", "test", "main.go", "main_test.go")
	cmd.Dir = root
	if b, err := cmd.CombinedOutput(); err != nil {
		t.Fatalf("%v: %s", err, b)
	}
}

func TestModuleTypePosition(t *testing.T) {
	root := t.TempDir()
	entry := typedProject(t, root, `main()=>{}`)
	lib := moduleFile(t, root, "lib/scan.gr", `import m "../model.gr"
// 类型错误发生在第二个参数
pub bad()=>m.Token("中😀",true)`)
	for _, lang := range []string{"en", "zh"} {
		var out bytes.Buffer
		if run([]string{"--lang=" + lang, "check", entry}, &out, &out) != 1 || !strings.HasPrefix(out.String(), "[E071] "+lib+":3:25 ") || !strings.Contains(out.String(), "model.gr.Span") {
			t.Fatalf("%s: %s", lang, out.String())
		}
	}
}

func TestModuleTypeFormat(t *testing.T) {
	root := t.TempDir()
	file := moduleFile(t, root, "lib.gr", `import a "missing.gr" // kept
pub type Node{value:a.Value}
pub f(x):result[Node,a.Err]=>ok(Node(a.Value(x)))`)
	var out bytes.Buffer
	if run([]string{"fmt", "--check", file}, &out, &out) != 1 || out.String() != file+"\n" {
		t.Fatal(out.String())
	}
	out.Reset()
	if run([]string{"fmt", "-w", file}, &out, &out) != 0 || run([]string{"fmt", "--check", file}, &out, &out) != 0 || out.Len() != 0 {
		t.Fatal(out.String())
	}
	if run([]string{"fmt", file}, &out, &out) != 0 || out.String() != `import a "missing.gr" // kept
pub type Node { value: a.Value }
pub f(x): result[Node, a.Err] => ok(Node(a.Value(x)))
` {
		t.Fatal(out.String())
	}
}
