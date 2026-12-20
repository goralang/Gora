package main

import (
	"bytes"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
)

func TestCLI(t *testing.T) {
	var out, stderr bytes.Buffer
	if run([]string{"emit", "../../examples/main.gr"}, &out, &stderr) != 0 || !strings.Contains(out.String(), "GET /ping") {
		t.Fatal(stderr.String())
	}
	bad := filepath.Join(t.TempDir(), "bad.gr")
	if err := os.WriteFile(bad, []byte("// 端口\r\napp 0"), 0600); err != nil {
		t.Fatal(err)
	}
	for _, lang := range []string{"zh", "en"} {
		out.Reset()
		stderr.Reset()
		msg := "invalid port number"
		if lang == "zh" {
			msg = "无效的端口号"
		}
		if run([]string{"emit", bad, "--lang=" + lang}, &out, &stderr) != 1 || out.Len() != 0 || !strings.Contains(stderr.String(), "[E006] "+bad+":2:5  "+msg) {
			t.Fatal(stderr.String())
		}
	}
	if run([]string{"emit", bad, "-o", "file"}, &out, &stderr) != 2 {
		t.Fatal("invalid flags accepted")
	}
}

// Test the generated handler with real net/http dispatch and no open port.
func TestGeneratedServer(t *testing.T) {
	dir := t.TempDir()
	write := func(name, body string) string {
		path := filepath.Join(dir, name)
		if err := os.WriteFile(path, []byte(body), 0600); err != nil {
			t.Fatal(err)
		}
		return path
	}
	write("helper.gr", `pub twice(n) => n+n`)
	src := write("app.gr", `import helper "helper.gr"
 add(a,b) => a+b
 valid(n) => { if n > 0 { ret true } else { ret false } }
 app 1 {
 GET "/" => {ret 200 {}}
 GET "/sum" => {let n=add(10,helper.twice(10)) if valid(n) {ret 200 {result:n,ok:true}} ret 400 {}}
 GET "/failure" => {err("missing") ? {ok(x)=>ret 200 {} err(e)=>ret 404 {error:e}}}
 GET "/a/b" => {ret 201 {msg:"中文", quote:"\""}}
 }`)
	var out, stderr bytes.Buffer
	if run([]string{"emit", src}, &out, &stderr) != 0 {
		t.Fatal(stderr.String())
	}
	write("main.go", out.String())
	write("main_test.go", `package main
 import ("testing";"net/http/httptest";"encoding/json")
 func TestHTTP(t *testing.T){
 mux:=routes()
 for _,tc:=range []struct{method,path string;code int}{
 {"GET","/",200},{"GET","/sum",200},{"GET","/a/b",201},{"GET","/missing",404},{"GET","/failure",404},{"POST","/a/b",405},{"HEAD","/a/b",201},
 }{
 w:=httptest.NewRecorder()
 mux.ServeHTTP(w,httptest.NewRequest(tc.method,tc.path,nil))
 if w.Code!=tc.code{t.Fatalf("%v: %d",tc,w.Code)}
 if tc.path=="/failure"{
 var body map[string]string
 if json.Unmarshal(w.Body.Bytes(),&body)!=nil||body["error"]!="missing"{t.Fatal(w)}
 }
 if tc.path=="/sum"{
 var sum struct{Result int;Ok bool}
 if json.Unmarshal(w.Body.Bytes(),&sum)!=nil||sum.Result!=30||!sum.Ok{t.Fatal(w)}
 }
 if tc.method=="GET"&&tc.code==201{
 var body map[string]string
 if json.Unmarshal(w.Body.Bytes(),&body)!=nil||body["msg"]!="中文"||body["quote"]!="\""||w.Header().Get("Content-Type")!="application/json; charset=utf-8"{t.Fatal(w)}
 }
 }
 }`)
	cmd := exec.Command("go", "test", "main.go", "main_test.go")
	cmd.Dir = dir
	if b, err := cmd.CombinedOutput(); err != nil {
		t.Fatalf("%v: %s", err, b)
	}
}

func TestCheck(t *testing.T) {
	var out, stderr bytes.Buffer
	if run([]string{"check", "../../examples/expressions.gr"}, &out, &stderr) != 0 || out.Len()+stderr.Len() != 0 {
		t.Fatalf("%s %s", out.String(), stderr.String())
	}
	file := filepath.Join(t.TempDir(), "err.gr")
	if err := os.WriteFile(file, []byte("let x = 1\nx = 2\napp 80 {GET \"/\" => {ret 200 {}}}"), 0600); err != nil {
		t.Fatal(err)
	}
	for _, mode := range []string{"check", "emit", "build", "run"} {
		stderr.Reset()
		if run([]string{mode, file, "--lang=zh"}, &out, &stderr) != 1 || out.Len() != 0 || !strings.Contains(stderr.String(), "[E013] "+file+":2:1  不能修改不可变变量") {
			t.Fatal(mode, stderr.String())
		}
	}
}

func TestAnnotatedConstructorsCLI(t *testing.T) {
	source := filepath.Join(t.TempDir(), "fields.gr")
	err := os.WriteFile(source, []byte(`
type Item { label: string, count: int }
trace(x) => { print(x) ret x }
main() => {
    let a = Item { count: trace(1), label: trace("word") }
    let b = Item(trace(a.label), trace(a.count))
    print(b.label,b.count)
    let bad = Item("bad",args()[0])
    print(bad)
}`), 0600)
	if err != nil {
		t.Fatal(err)
	}
	var out, stderr bytes.Buffer
	if code := run([]string{"run", source, "--", "1"}, &out, &stderr); code != 1 || !strings.Contains(stderr.String(), "Gora runtime error") || out.String() != "1\nword\nword\n1\nword 1\n" {
		t.Fatalf("exit=%d stdout=%q stderr=%q", code, out.String(), stderr.String())
	}
}

func TestResultCLI(t *testing.T) {
	var out, stderr bytes.Buffer
	if code := run([]string{"run", "../../examples/diagnostics.gr"}, &out, &stderr); code != 0 || out.String() != "abc 11 14\nempty 缺少单词 11 11\n" {
		t.Fatalf("exit=%d stdout=%q stderr=%q", code, out.String(), stderr.String())
	}
	out.Reset()
	stderr.Reset()
	file := filepath.Join(t.TempDir(), "result.gr")
	err := os.WriteFile(file, []byte(`
    type Failure {msg:string}
    probe(x):result[bool,Failure]=>{print("called") ret ok(x)}
    forward(x):result[bool,Failure]=>{
        probe(x) ? {
            ok(b)=>ret ok(b)
            err(e)=>ret err(e)
        }
    }
    main()=>{
        forward(false) ? {
            ok(b)=>{print(b)}
            err(e)=>{print(e.msg)}
        }
        let bad=probe(args()[0])
    }`), 0600)
	if err != nil {
		t.Fatal(err)
	}
	if code := run([]string{"run", file, "--", "false"}, &out, &stderr); code != 1 || !strings.Contains(stderr.String(), "Gora runtime error") || out.String() != "called\nfalse\ncalled\n" {
		t.Fatalf("exit=%d stdout=%q stderr=%q", code, out.String(), stderr.String())
	}
}
