package codegen

import (
	"fmt"
	"os"
	"strings"
	"testing"
)

func TestRecordService(t *testing.T) {
	example, err := os.ReadFile("../../examples/diagnostics.gr")
	if err != nil {
		t.Fatal(err)
	}
	defs, _, ok := strings.Cut(string(example), "show(")
	if !ok {
		t.Fatal("missing diagnostics example")
	}
	var src strings.Builder
	src.WriteString(defs)
	src.WriteString(`
 type Range{start:int,end:int}
 type Legacy{item}
 type N0{x:string}
 untyped(x)=>read_word(x,0,len(x))
 as_token(v):result[Token,Diagnostic]=>ok(v)
 as_error(v):result[Token,Diagnostic]=>err(v)
 from_result(v):result[Token,Diagnostic]=>v
 make(v)=>Token("abc",v)
 anonymous(v)=>({value:v})
 legacy(v)=>Legacy(v)
 invalid(x)=>err(x)
 `)
	for i := 1; i <= 28; i++ {
		fmt.Fprintf(&src, "type N%d {a:N%d,b:N%d}\n", i, i-1, i-1)
	}
	src.WriteString(`
 app 80 {
    GET "/static" => {
        read_word("abc",0,3) ? {ok(t)=>ret 200 t err(d)=>ret 422 d}
    }
    GET "/word/:x" (r) => {
        let value=read_word(r.x,0,len(r.x))
        value ? {ok(t)=>ret 200 t err(d)=>ret 422 d}
    }
    POST "/lookup" (r) => {
        untyped(r.json.text) ? {ok(t)=>ret 200 t err(d)=>ret 422 d}
    }
    GET "/mutable" (r) => {
        let~ out=ok(0)
        out=read_word("",0,0)
        out ? {err(d)=>ret 422 {end:d.span.end} ok(t)=>ret 200 {}}
    }
    POST "/span" (r) => {ret 200 make(r.json.span)}
    GET "/wrong" (r) => {ret 200 make(Range(0,3))}
    GET "/object" (r) => {ret 200 anonymous(Span(0,3))}
    GET "/legacy" (r) => {ret 200 legacy(Span(0,3))}
    GET "/untyped" (r) => {let x=invalid(Span(0,3)) ret 200 {}}
    GET "/bad-ok" (r) => {let x=as_token(Span(0,3)) ret 200 {}}
    GET "/bad-err" (r) => {let x=as_error("oops") ret 200 {}}
    GET "/bad-result" (r) => {let x=from_result(0) ret 200 {}}
    GET "/bad-forward" (r) => {let x=from_result(err("oops")) ret 200 {}}
    GET "/limit/:x" (r) => {
        let n0=N0(r.x)
 `)
	for i := 1; i <= 28; i++ {
		fmt.Fprintf(&src, "let n%d=N%d(n%d,n%d)\n", i, i, i-1, i-1)
	}
	src.WriteString(`ret 200 n28}}`)
	testService(t, src.String(), "records_test.go")
}
