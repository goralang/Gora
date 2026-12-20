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
			app, e := parser.Parse(src)
			if e == nil && (app.Port != nil || len(app.Views) > 0) {
				// Service syntax has its own fixtures until P2.
				return
			}
			root, err = app, e
		}
		args = append(args, "input.gr")
		if err != nil {
			ts, lexErr := lexer.Scan(src)
			if lexErr != nil {
				check(t, src, 1, lexerDiagnostic(src, lexErr), args...)
				return
			}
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
	check(t, "app 80{GET \"/\"=>{ret 200 {}}}", 1, "[unsupported-service] input.gr:1:1 [0, 3)\n", "--ast", "input.gr")
	check(t, `view home=>"x" main()=>{}`, 1, "[unsupported-service] input.gr:1:1 [0, 4)\n", "--ast", "input.gr")
}
