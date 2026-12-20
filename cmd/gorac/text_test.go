package main

import (
	"bytes"
	"os/exec"
	"strings"
	"testing"
)

func TestTextLibrary(t *testing.T) {
	root := t.TempDir()
	// Neither the compiler nor its generated program needs these files.
	moduleFile(t, root, "std/text", "@")
	moduleFile(t, root, "std/text.gr", "@")
	moduleFile(t, root, "lib/count.gr", `import u "std/text"
type byte_len { n:int }
pub count(s) => u.byte_len(s) + byte_len(1).n`)
	entry := moduleFile(t, root, "main.gr", `import t "std/text"
import helper "lib/count.gr"
byte_len(s) => 99
rune_count(s) => 88
byte_slice() => 77
main() => {
    let s=args()[0]
    print(t.byte_slice(s,3,7),byte_slice())
    print(t.byte_len(s),t.rune_count(s),join(t.split(s,""),"|"))
    print(byte_len(s),rune_count(s),helper.count(s),len([1,2]))
    print(t.byte_len(""),t.rune_count(""),len(t.split("","")))
    print(join(t.split("a::b::","::"),"+"))
}`)
	var out bytes.Buffer
	want := "😀 77\n10 4 中|😀|e|\u0301\n99 88 11 2\n0 0 0\na+b+\n"
	if run([]string{"run", entry, "--", "中😀e\u0301"}, &out, &out) != 0 || out.String() != want {
		t.Fatalf("got %q, expected %q", out.String(), want)
	}
}

func TestTextLibraryDiagnostics(t *testing.T) {
	for _, tc := range []struct{ src, code, detail string }{
		{`import t "std/missing" main()=>{}`, "E087", "std/missing"},
		{`import t "std/text" import duplicate "std/text" main()=>{}`, "E080", "std/text"},
		{`import t "std/text" main()=>{print(t.upper("abc"))}`, "E083", "t.upper"},
		{`import t "std/text" main()=>{print(rune_count("a"))}`, "E021", "rune_count"},
		{`import t "std/text" main()=>{print(t.byte_slice("x",0))}`, "E022", "t.byte_slice"},
		{`import t "std/text" main()=>{print(t.byte_slice(1,0,1))}`, "E014", "t.byte_slice"},
		{`import t "std/text" main()=>{print(t.byte_slice("x",true,1))}`, "E014", "t.byte_slice"},
		{`import t "std/text" main()=>{print(t.byte_slice("x",0,"1"))}`, "E014", "t.byte_slice"},
		{`import t "std/text" app 80 {GET "/" => {ret 200 {s:t.byte_slice("中",0,1)}}}`, "E034", "E034"},
		{`import t "std/text" main()=>{print(t.byte_len())}`, "E022", "t.byte_len"},
		{`import t "std/text" main()=>{print(t.rune_count("a",1))}`, "E022", "t.rune_count"},
		{`import t "std/text" main()=>{print(t.split("a"))}`, "E022", "t.split"},
		{`import t "std/text" main()=>{print(t.byte_len(none))}`, "E014", "t.byte_len"},
		{`import t "std/text" main()=>{print(t.rune_count([1,2]))}`, "E014", "t.rune_count"},
		{`import t "std/text" main()=>{print(t.split("a",true))}`, "E014", "t.split"},
		{`import t "std/text" main()=>{let t=1 print(t.byte_len("a"))}`, "E082", "t"},
	} {
		root := t.TempDir()
		moduleFile(t, root, "std/missing", `pub f()=>1`)
		entry := moduleFile(t, root, "main.gr", tc.src)
		for _, lang := range []string{"en", "zh"} {
			var out, stderr bytes.Buffer
			if run([]string{"--lang=" + lang, "check", entry}, &out, &stderr) != 1 || out.Len() != 0 ||
				!strings.HasPrefix(stderr.String(), "["+tc.code+"] "+entry+":1:") || !strings.Contains(strings.SplitN(stderr.String(), "\n", 2)[0], tc.detail) {
				t.Errorf("%s: %s", tc.src, stderr.String())
			}
		}
	}
}

func TestTextLibraryHTTP(t *testing.T) {
	root := t.TempDir()
	entry := moduleFile(t, root, "main.gr", `import t "std/text"
byte_len(s)=>0
count(s)=>t.rune_count(s)
app 80 {
    GET "/static" => {
        let s="中😀"
        ret 200 {bytes:t.byte_len(s),points:count(s),last:t.byte_slice(s,3,7),parts:t.split(s,"")}
    }
    GET "/dynamic/:s" (r) => {
        ret 200 {bytes:t.byte_len(r.s),points:count(r.s),last:t.byte_slice(r.s,3,7),parts:t.split(r.s,"")}
    }
    GET "/cut/:s" (r) => {ret 200 {short:t.byte_slice(r.s,0,1)}}
    GET "/invalid" (r) => {ret 200 {n:count([1,2])}}
}`)
	var out bytes.Buffer
	if run([]string{"emit", entry}, &out, &out) != 0 {
		t.Fatal(out.String())
	}
	moduleFile(t, root, "main.go", out.String())
	moduleFile(t, root, "main_test.go", `package main
import ("testing";"net/http/httptest";"encoding/json")
func TestHTTP(t *testing.T) {
    mux:=routes()
    for _,path:=range []string{"/static","/dynamic/中😀","/invalid","/cut/中"} {
        w:=httptest.NewRecorder()
        mux.ServeHTTP(w,httptest.NewRequest("GET",path,nil))
        if path=="/invalid" || path=="/cut/中" {
            if w.Code!=500 {t.Fatalf("expected runtime type error, got %d %s",w.Code,w.Body)}
            continue
        }
        var b struct{Bytes,Points int; Parts []string; Last string}
        if w.Code!=200 || json.Unmarshal(w.Body.Bytes(),&b)!=nil || b.Bytes!=7 || b.Last!="😀" || b.Points!=2 || len(b.Parts)!=2 || b.Parts[0]!="中" || b.Parts[1]!="😀" {
            t.Fatalf("%s: %d %s",path,w.Code,w.Body)
        }
    }
}`)
	cmd := exec.Command("go", "test", "main.go", "main_test.go")
	cmd.Dir = root
	if b, err := cmd.CombinedOutput(); err != nil {
		t.Fatalf("%v: %s", err, b)
	}
}
