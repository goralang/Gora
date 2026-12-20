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
	src := write("app.gr", `app 1 {
 GET "/" => {ret 200 {}}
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
 {"GET","/",200},{"GET","/a/b",201},{"GET","/missing",404},{"POST","/a/b",405},{"HEAD","/a/b",201},
 }{
 w:=httptest.NewRecorder()
 mux.ServeHTTP(w,httptest.NewRequest(tc.method,tc.path,nil))
 if w.Code!=tc.code{t.Fatalf("%v: %d",tc,w.Code)}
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
