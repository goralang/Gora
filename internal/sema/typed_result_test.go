package sema

import (
	"encoding/json"
	"fmt"
	"strings"
	"testing"

	"github.com/goralang/Gora/internal/diag"
)

const wordTypes = `
 type Token {text:string,span:Span}
 type Diagnostic {code:string,span:Span}
 type Range {start:int,end:int}
 type Span {start:int,end:int}
`

const wordFunctions = `
 forward(x): result[Token, Diagnostic] => lookup(x)
 lookup(x): result[Token, Diagnostic] => {
    let span=Span(0,len(x))
    if x=="" {ret err(Diagnostic("empty",span))}
    ret ok(Token{span:span,text:x})
 }
`

func TestTypedResultRoutes(t *testing.T) {
	service, err := analyze(wordTypes + wordFunctions + `
 result(x) => forward(x)
 copy(x): result[Token,Diagnostic] => {
    let out=forward(x)
    ret out
 }
 app 80 {
    GET "/ok" => {
        let r=copy("abc")
        r ? {ok(t)=>ret 200 t err(d)=>ret 422 d}
    }
    GET "/err" => {
        result("") ? {err(d)=>ret 422 d ok(t)=>ret 200 t}
    }
    GET "/mutable" => {
        let~ item=ok(0)
        item=forward("")
        item ? {
            ok(t)=>ret 200 {}
            err(d)=>ret 400 {code:d.code,n:d["span"].end}
        }
    }
    GET "/read" => {
        let~ t=Token("abc",Span(0,3))
        ret 200 {end:t.span.end,missing:t.span["unknown"]}
    }
 }`)
	if err != nil {
		t.Fatal(err)
	}
	for i, want := range []string{
		`{"span":{"end":3,"start":0},"text":"abc"}`,
		`{"code":"empty","span":{"end":0,"start":0}}`,
		`{"code":"empty","n":0}`,
		`{"end":3,"missing":null}`,
	} {
		got, err := json.Marshal(service.Routes[i].Body)
		if err != nil || string(got) != want {
			t.Errorf("%d: %s %v", i, got, err)
		}
	}
}

func TestNestedDiagnostics(t *testing.T) {
	for _, tc := range []struct{ src, code, at, arg string }{
		{`type A{x:A}`, "E072", "A}", "A -> A"},
		{`type X{y:Y} type Y{z:Z} type Z{y:Y}`, "E072", "Y}", "Y -> Z -> Y"},
		{`type X{y:Missing}`, "E070", "Missing", "Missing"},
		{`type R{x:Span} f()=>R({start:0,end:3})`, "E071", "{start:0", "R.x"},
		{`bad()=>Token("x",Range(0,1))`, "E071", "Range(0", "Token.span"},
		{`bad()=>Token{text:"x",span:none}`, "E071", "none", "Token.span"},
		{`bad(x)=>Token("x",x).span.missing`, "E029", "missing", "missing"},
		{`bad():result[Missing,string]=>err("")`, "E073", "Missing", "Missing"},
		{`bad():result[bool,int]=>ok(true)`, "E073", "int]", "int"},
		{`bad():result[int,string]=>1`, "E074", "1", ""},
		{`bad():result[int,string]=>{if false {ret ok(false)} ret ok(2)}`, "E075", "false)", "ok"},
		{`bad():result[Token,Diagnostic]=>err("empty")`, "E075", `"empty"`, "err"},
		{`bad():result[Token,Diagnostic]=>ok(Diagnostic("x",Span(1,1)))`, "E075", `Diagnostic("x"`, "ok"},
		{`bad():result[Token,string]=>forward("abc")`, "E075", "forward(", "err"},
		{`bad():result[int,Diagnostic]=>{let x=forward("") ret x}`, "E075", "x}", "ok"},
		{`bad()=>{let x=forward("") x ? {ok(t)=>ret t.code err(d)=>ret d.code}}`, "E029", "code err", "code"},
		{`bad()=>{forward("a") ? {ok(t)=>ret t.text err(d)=>ret d.text}}`, "E029", "text}", "text"},
		{`bad()=>{forward("") ? {ok(t)=>ret t.span.text err(d)=>ret 1}}`, "E029", "text err", "text"},
	} {
		src := wordTypes + wordFunctions + tc.src + ` main()=>{}`
		_, err := analyze(src)
		d, ok := err.(*diag.Error)
		if !ok || d.Code != tc.code || d.Offset != strings.LastIndex(src, tc.at) || d.Arg != tc.arg {
			t.Errorf("%s: %#v, want %s at %s", tc.src, err, tc.code, tc.at)
			continue
		}
		for _, lang := range []string{"en", "zh"} {
			if msg := d.Render("test.gr", src, lang); strings.Contains(msg, "%!") || !strings.Contains(msg, tc.arg) {
				t.Error(msg)
			}
		}
	}
}

func TestTypedResultBoundaries(t *testing.T) {
	for _, tc := range []struct{ src, code string }{
		{`bad()=>err(Span(0,1))`, "E027"},
		{`bad():result[Token,string]=>read_file("missing")`, "E075"},
		{`bad():result[string,Diagnostic]=>read_file("missing")`, "E075"},
		{`bad(x):result[string,Diagnostic]=>{let r=err(x) ret r}`, "E075"},
		{`bad():result[string,string]=>write_file("unused","x")`, "E075"},
		{`bad():result[int,Span]=>{let x=err(Span(0,1)) ret x}`, "E027"},
		{`bad():result[int,string]=>{if true {ret ok(1)}}`, "E020"},
		{`bad()=>({s:Span(0,1)})`, "E014"},
		{`type Old{s} bad()=>Old(Span(0,1))`, "E014"},
		{`bad()=>[ok(Span(0,1))]`, "E014"},
		{`bad():result[int,string]=>ok(none)`, "E075"},
	} {
		if _, err := analyze(wordTypes + tc.src + ` main()=>{}`); err == nil || err.(*diag.Error).Code != tc.code {
			t.Errorf("%s: %v", tc.src, err)
		}
	}
	for _, tc := range []struct{ fn, code string }{
		{`pass(x):result[int,string]=>ok(x)`, "E075"},
		{`pass(x):result[int,string]=>x`, "E074"},
	} {
		_, err := analyze(tc.fn + ` app 80 {GET "/" => {pass("x") ? {ok(t)=>ret 200 {} err(e)=>ret 400 {}}}}`)
		if err == nil || err.(*diag.Error).Code != tc.code {
			t.Errorf("%s: %v", tc.fn, err)
		}
	}
}

func TestSharedRecordExpansionLimit(t *testing.T) {
	var src strings.Builder
	src.WriteString(`type N0{x:int} let n0=N0(1) `)
	for i := 1; i <= 32; i++ {
		fmt.Fprintf(&src, "type N%d{a:N%d,b:N%d} let n%d=N%d(n%d,n%d) ", i, i-1, i-1, i, i, i-1, i-1)
	}
	src.WriteString(`app 80 {GET "/" => {ret 200 n32}}`)
	if _, err := analyze(src.String()); err == nil || err.(*diag.Error).Code != "E018" {
		t.Fatal(err)
	}
}
