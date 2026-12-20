package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io/fs"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"testing"

	"github.com/goralang/Gora/internal/diag"
	"github.com/goralang/Gora/internal/lexer"
	"github.com/goralang/Gora/internal/parser"
)

// Project the Go parser's result before module loading or name resolution.
// Omit nulls but retain zero values and explicitly empty argument/field lists.
func syntaxProjection(t *testing.T, root any) any {
	t.Helper()
	data, err := json.Marshal(root)
	if err != nil {
		t.Fatal(err)
	}
	var tree map[string]any
	if err := json.Unmarshal(data, &tree); err != nil {
		t.Fatal(err)
	}
	for _, k := range []string{"Path", "ID", "Builtins", "Libraries", "Runtime", "MainFallsThrough"} {
		delete(tree, k)
	}
	var visit func(any)
	visit = func(node any) {
		switch v := node.(type) {
		case map[string]any:
			for k, child := range v {
				switch k {
				case "Target", "Resolved", "Signature", "Builtin", "Concurrent":
					delete(v, k)
				default:
					if child == nil {
						delete(v, k)
					} else {
						visit(child)
					}
				}
			}
		case []any:
			for _, child := range v {
				visit(child)
			}
		}
	}
	visit(tree)
	return tree
}

func compareAST(t *testing.T, path string, want, got any) {
	t.Helper()
	switch expected := want.(type) {
	case map[string]any:
		actual, ok := got.(map[string]any)
		if !ok {
			t.Fatalf("%s: got %T, want object", path, got)
		}
		var keys []string
		for k := range expected {
			keys = append(keys, k)
		}
		sort.Strings(keys)
		for _, k := range keys {
			compareAST(t, path+"."+k, expected[k], actual[k])
		}
		for k := range actual {
			if _, ok := expected[k]; !ok {
				t.Fatalf("%s.%s: unexpected field %.100v", path, k, actual[k])
			}
		}
	case []any:
		actual, ok := got.([]any)
		if !ok || len(expected) != len(actual) {
			t.Fatalf("%s: got %T with %d elements, want array with %d", path, got, len(actual), len(expected))
		}
		for i, v := range expected {
			compareAST(t, fmt.Sprintf("%s[%d]", path, i), v, actual[i])
		}
	default:
		if want != got {
			t.Fatalf("%s: got %.100v, want %.100v", path, got, want)
		}
	}
}

func TestGoraFrontendAST(t *testing.T) {
	check := buildFrontend(t, t.TempDir())
	compare := func(t *testing.T, src string, library bool) {
		t.Helper()
		var root any
		var err error
		args := []string{"--ast"}
		if library {
			args = append(args, "--library")
			root, err = parser.ParseLibrary(src, 0)
		} else {
			root, err = parser.Parse(src)
		}
		args = append(args, "input.gr")
		if err != nil {
			ts, lexErr := lexer.Scan(src)
			if lexErr != nil {
				want := lexerDiagnostic(src, lexErr)
				check(t, src, 1, want, "--tokens", "input.gr")
				check(t, src, 1, want, args...)
				return
			}
			// A parser diagnostic must not be reported by the scanner.
			check(t, src, 0, "", "--tokens", "input.gr")
			d := err.(*diag.Error)
			for _, tok := range ts {
				if tok.Offset == d.Offset {
					check(t, src, 1, frontendDiagnostic(src, d, len(tok.Text)), args...)
					return
				}
			}
			t.Fatalf("no token at offset %d", d.Offset)
		}
		data := check(t, src, 0, "", args...)
		if !bytes.HasSuffix(data, []byte("\n")) || !bytes.Equal(data, check(t, src, 0, "", args...)) {
			t.Fatal("missing final LF or unstable AST")
		}
		var got any
		if err := json.Unmarshal(data, &got); err != nil {
			t.Fatalf("invalid AST %.120q: %v", data, err)
		}
		compareAST(t, "$", syntaxProjection(t, root), got)
	}
	for i, src := range []string{
		"", "main()=>{}", "pub f(x)=>x+2*3", "f()=>1", "main()=>{let x=1+2*3}",
		`import m "missing.gr" main()=>{print(missing)}`,
		`import m "m\/\u4e2d.gr" pub type X{a,b:m.B,c:int} pub f(x,y):result[m.B,X]=>m.B{b:x}`,
		`f(x)=>({x:x,if:"a\\b"}) g()=>({}) h()=>m.call()`,
		`pub(x)=>x import(x)=>x view(x)=>x layout(x)=>x main()=>{}`,
		`main()=>{if x.else {} else if f({a:1}){} -<-c ? {ok(x)=>ret x err(e)=>ret e}}`,
		`f()=>((m.T{x:1})) g()=>m.f() h()=>(m.f().value[2]) i()=>(([]))`,
		`type T{x} let~ a=0 a=1 main()=>{let~ x=[[],{},f,f(),m.f(),m.T{x:1},x.y.z] x[]=-1 x[x[0]]=x[1..][..2][..] print((a+b)*c,2- -1,2-3-4,-a.b[1],a< -1)}`,
		`main()=>{if true{}else if false{}else{exit(1)}loop x in [1,2]{print(x)}}`,
		`main()=>{xs[0]?{err(e)=>ret e ok(v)=>{ret v}}}`,
		`main()=>{foo([1,{x:2}])?{ok(x)=>ret x err(e)=>ret e}}`,
		`main()=>{let c=chan() go{c<- -1}print(<-c) close(c)}`,
		`main()=>{(<-c)?{err(e)=>ret e ok(v)=>ret v} [<-c]?{ok(v)=>ret v err(e)=>ret e}}`,
		`view home=>"x" main()=>{}`,
		`layout base=>file"missing.html" component nav=>"x" view home layout base=>"中" app 80{GET "/"=>{ret 200 view home} POST "/"=>{ret 201 html "✓",{}}}`,
		`app 65535{cors "HTTPS://ExAMPle.com:443" static "\u002fcss"=>"web\/css" GET "/css/x"=>{ret 200 html "hi"} cors "http://127.0.0.1:0081" POST "\/u\/:id/p/\u003aslug"(r)=>{ret 599 view item,{p:r.slug}} static "/js"=>"assets"}`,
		`app 80{cors "http://[::]" cors "https://[2001:0DB8::1]:8443" cors "http://[1:0:0:2:0:0:3:4]" cors "http://[1:2:3:4:5:6:0:8]" cors "http://[::192.0.2.1]" static "/a"=>"b"}`,
		`html()=>"ok" view(x)=>x app 80{GET "/"=>{if x{ret 200 html()}ret 200 view(x)}}`,
		`f()=>{ret 1} app 80{GET "/"=>{let c=chan() go{c<-f() close(c)} (<-c)?{ok(x)=>ret 200 x err(e)=>{ret 400 e}}}}`,
		`app 0{}`, `app 65536{}`, `app 80{cors "http://localhost"}`, `app 80{GET "/"(r=>{}}`,
		`app 80{GET "/"=>{}GET "/"=>{}}`, `app 80{GET "/x"=>{}GET "\u002fx"=>{}}`,
		`app 80{GET "/a/:x"=>{}GET "/:y/b"=>{}}`, `app 80{GET "/:x"=>{}GET "/:y"=>{}}`,
		`app 80{GET "/:json"=>{}}`, `app 80{GET "/:x/:x"=>{}}`, `app 80{GET "/a/"=>{}}`,
		`app 80{static "/css"=>"../css"}`, `app 80{static "/css"=>"a" GET "/:dir/x"=>{}}`,
		`app 80{GET "/:dir/x"=>{} static "/css"=>"a"}`, `app 80{static "/css"=>"a" static "/css"=>"b"}`,
		`app 80{cors "https://host/" GET "/"=>{}}`, `app 80{cors "http://[::ffff:192.0.2.1]" GET "/"=>{}}`,
		`app 80{cors "HTTP://[::1]:80" GET "/"=>{} cors "http://[0:0:0:0:0:0:0:1]"}`,
		`app 80{GET "/"=>{ret 204 {}}}`, `app 80{GET "/"=>{ret 205 {}}}`, `app 80{GET "/"=>{ret 304 {}}}`,
		`app 80{GET "/"=>{ret 200 html "x",{a:1,a:2}}}`, `app 80{GET "/"=>{ret 200 view home,`,
		`app 80{GET "/"=>{ret 200 "x`, `main()=>{print("中😀") @}`,
		`main()=>{let x=01}`, `main()=>{let =1 @}`, `main()=>{print("中😀")`, `f(x,x)=>x`, `type T{x,x}`,
		`main()=>{f()?{ok(x)=>ret x}}`, `main()=>{let x=[1,]}`, `main()=>{a[1..]=2}`,
		"main()=>{let x=" + strings.Repeat("(", 255) + "1" + strings.Repeat(")", 255) + "}",
		"main()=>{let x=" + strings.Repeat("(", 256) + "1" + strings.Repeat(")", 256) + "}",
		"main()=>{let x=" + strings.Repeat("-", 220) + "1}",
		"main()=>{" + strings.Repeat("if true {", 200) + strings.Repeat("}", 201),
	} {
		t.Run(fmt.Sprintf("case-%d", i), func(t *testing.T) { compare(t, src, false); compare(t, src, true) })
	}
	err := filepath.WalkDir(filepath.Join("..", "..", "examples"), func(path string, d fs.DirEntry, err error) error {
		if err != nil || d.IsDir() || filepath.Ext(path) != ".gr" {
			return err
		}
		data, err := os.ReadFile(path)
		if err != nil {
			return err
		}
		t.Run(filepath.ToSlash(path), func(t *testing.T) {
			compare(t, string(data), false)
			compare(t, string(data), true)
		})
		return nil
	})
	if err != nil {
		t.Fatal(err)
	}
	// Pin error priority and exclusive end offsets independently of the Go parser.
	check(t, `main()=>{let =1 @}`, 1, "[E001] input.gr:1:17 [16, 17)\n", "--ast", "input.gr")
	check(t, `main()=>{print("中😀")`, 1, "[E003] input.gr:1:21 [25, 25)\n", "--ast", "input.gr")
	check(t, `app 80{GET "/"=>{}GET "/"=>{}}`, 1, "[E009] input.gr:1:23 [22, 25)\n", "--ast", "input.gr")
	check(t, "main()=>{let x="+strings.Repeat("(", 256)+"1"+strings.Repeat(")", 256)+"}",
		1, "[E018] input.gr:1:272 [271, 272)\n", "--ast", "input.gr")
}
