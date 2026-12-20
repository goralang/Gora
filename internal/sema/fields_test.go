package sema

import (
	"reflect"
	"strings"
	"testing"

	"github.com/goralang/Gora/internal/diag"
	"github.com/goralang/Gora/internal/value"
)

func TestUnannotatedFieldsAndTypeNames(t *testing.T) {
	service, err := analyze(`
 type int { string, bool }
 string(x) => x
 bool() => err("")
 app 80 {
    GET "/" => {
        let int = int(string("word"), none)
        let other = int { bool: [1, false], string: 3 }
        bool() ? {
            ok(x) => ret 500 {}
            err(e) => ret 200 { kind: int.string, val: int.bool, xs: other.bool, n: other.string, msg: e }
        }
    }
 }`)
	if err != nil {
		t.Fatal(err)
	}
	want := map[string]any{"kind": "word", "val": value.None{}, "xs": []any{int64(1), false}, "n": int64(3), "msg": ""}
	if got := service.Routes[0].Body; !reflect.DeepEqual(got, want) {
		t.Fatalf("%#v, want %#v", got, want)
	}
}

func TestFieldAnnotations(t *testing.T) {
	service, err := analyze(`
    type Part { start: int, text: string, valid: bool, extra }
    type int { value }
    part(n) => Part { extra: none, valid: false, text: "中", start: n }
    select(key) => {
        let p = Part(7,key,true,none)
        ret Part(p[p.text],"z",false,none)
    }
    app 80 {
        GET "/lookup" => {ret 200 select("start")}
        GET "/key" => {
            let~ key="text"
            key="start"
            let p=Part(7,"z",false,none)
            ret 200 Part(p[key],p.text,false,none)
        }
        GET "/pos" => {ret 200 Part(-9223372036854775808, "中", false, none)}
        GET "/named" => {ret 200 part(-9223372036854775808)}
        GET "/mutable" => {
            let~ p = Part(0, "x", true, ["y"])
            p = Part(2, "z", false, 7)
            ret 200 Part(p.extra, p["text"], p.valid, p["missing"])
        }
    }`)
	if err != nil {
		t.Fatal(err)
	}
	for _, r := range service.Routes {
		want := map[string]any{"start": int64(-1 << 63), "text": "中", "valid": false, "extra": value.None{}}
		if r.Path == "/mutable" || r.Path == "/lookup" || r.Path == "/key" {
			want["start"], want["text"] = int64(7), "z"
		}
		if !reflect.DeepEqual(r.Body, want) {
			t.Fatalf("route %s: %#v", r.Path, r.Body)
		}
	}
}

func TestFieldDiagnostics(t *testing.T) {
	const prefix = `type Span {start:int,end:int} `
	for _, tc := range []struct{ src, at, code, field, actual string }{
		{`type A {x:float} main()=>{}`, "float", "E070", "float", ""},
		{prefix + `main()=>{let s=Span("0",1)}`, `"0"`, "E071", "Span.start", "string"},
		{prefix + `main()=>{if false {let s=Span{end:false,start:1}}}`, "false,", "E071", "Span.end", "bool"},
		{prefix + `unused()=>Span(1,none) main()=>{}`, "none", "E071", "Span.end", "none"},
		{prefix + `main()=>{let k="x" let a={x:false} let s=Span(a[k],1)}`, "[k]", "E071", "Span.start", "bool"},
		{prefix + `main()=>{let s=Span([],1)}`, "[]", "E071", "Span.start", "array"},
		{prefix + `type int {x} main()=>{let s=Span(int(1),2)}`, "int(1)", "E071", "Span.start", "record int"},
		{prefix + `main()=>{let s=Span(ok(1),2)}`, "ok(1)", "E071", "Span.start", "result"},
		{prefix + `make(x)=>Span(x,3) app 80 {GET "/" => {ret 200 make("x")}}`, "x,3", "E071", "Span.start", "string"},
		{prefix + `type Flag {valid:bool} build(x)=>Flag(Span(x,1).start) main()=>{}`, "start)", "E071", "Flag.valid", "int"},
	} {
		_, err := analyze(tc.src)
		d, ok := err.(*diag.Error)
		if !ok || d.Code != tc.code || d.Arg != tc.field || d.Offset != strings.Index(tc.src, tc.at) || d.Actual != tc.actual {
			t.Errorf("%s: %#v, want %s at %q", tc.src, err, tc.code, tc.at)
			continue
		}
		if d.Code == "E071" {
			for lang, word := range map[string]string{"en": "expects", "zh": "需要"} {
				msg := d.Render("check.gr", tc.src, lang)
				if !strings.Contains(msg, word+" "+d.Expected) || !strings.Contains(msg, tc.actual) || !strings.Contains(msg, tc.field) || strings.Contains(msg, "%!") {
					t.Error(msg)
				}
			}
		}
	}
}
