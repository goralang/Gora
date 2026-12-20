package sema

import (
	"encoding/json"
	"testing"

	"github.com/goralang/Gora/internal/diag"
)

func TestStaticValues(t *testing.T) {
	app, err := analyze(`
 type Token { kind, val }
 let x=Token("word","你好😀")
 let missing=Token{val:none,kind:"empty"}
 app 80 {
 GET "/" => {
  let xs=split("a,b,c",",")
  let ys=push(xs[1..],"d")
  ret 200 {
   n:len(x.val), ch:x.val[2], prefix:x.val[..2], empty:x.val[3..],
   no:missing.val==none, absent:x["unknown"], key:x["kind"],
   text:join(ys,"-"), count:len(xs), all:xs[..], blank:xs[1..1]
  }
 }
 GET "/t" => {ret 200 missing}
 }`)
	if err != nil {
		t.Fatal(err)
	}
	for i, want := range []string{
		`{"absent":null,"all":["a","b","c"],"blank":[],"ch":"😀","count":3,"empty":"","key":"word","n":3,"no":true,"prefix":"你好","text":"b-c-d"}`,
		`{"kind":"empty","val":null}`,
	} {
		data, err := json.Marshal(app.Routes[i].Body)
		if err != nil || string(data) != want {
			t.Fatalf("route %d: %s, %v", i, data, err)
		}
	}
}

func TestByteLenResolution(t *testing.T) {
	for _, tc := range []struct {
		src  string
		want int64
	}{
		{`let byte_len=2 let n=byte_len("中😀")+byte_len`, 9},
		{`let n=byte_len("中😀") byte_len(x)=>len(x)`, 2},
		{`type byte_len {n:int} let n=byte_len(42).n`, 42},
	} {
		svc, err := analyze(tc.src + ` app 80 {GET "/" => {ret 200 {count:n}}}`)
		if err != nil {
			t.Fatal(err)
		}
		if got := svc.Routes[0].Body["count"]; got != tc.want {
			t.Errorf("%s: got %v, want %d", tc.src, got, tc.want)
		}
	}
}

func TestValueErrors(t *testing.T) {
	for _, tc := range []struct{ src, code string }{
		{`type A {x,x} app 1 {GET "/" => {ret 200 {}}}`, "E010"},
		{`type A {x} type A {y} main()=>{}`, "E012"},
		{`type A {x} A(x)=>x main()=>{}`, "E012"},
		{`type A {x} main()=>{let a=A(1,2)}`, "E022"},
		{`type A {x} type B {x} main()=>{let~ a=A(1) a=B(1)}`, "E014"},
		{`main()=>{let a=Unknown{x:1}}`, "E040"},
		{`type A {x,y} main()=>{let a=A{x:1}}`, "E041"},
		{`type A {x} main()=>{let a=A{y:1}}`, "E042"},
		{`main(x)=>{}`, "E043"},
		{`app 1 {GET "/" => {exit(1)}}`, "E044"},
		{`app 1 {GET "/:x" (q) => {let r=read_file(q.x) ret 200 {}}}`, "E045"},
		{`main()=>{let a=write_file("file",1)}`, "E014"},
		{`main()=>{let a=join(["x",3],"")}`, "E014"},
		{`main()=>{let a=none+1}`, "E014"},
		{`main()=>{let n=byte_len()}`, "E022"},
		{`main()=>{let n=byte_len("a","b")}`, "E022"},
		{`main()=>{let n=byte_len(["a"])}`, "E014"},
		{`main()=>{let n=byte_len(none)}`, "E014"},
		{`f(s):result[string,string]=>ok(byte_len(s)) main()=>{}`, "E075"},
		{`byte_len(x)=>x byte_len(x,y)=>y main()=>{}`, "E012"},
		{`type byte_len {x} byte_len(x)=>x main()=>{}`, "E012"},
		{`f()=>byte_len("x") byte_len(x,y)=>y main()=>{}`, "E022"},
		{`trim(x)=>x main()=>{}`, "E012"},
		{`app 1 {GET "/" => {ret 200 {x:"你好"[2]}}}`, "E034"},
		{`app 1 {GET "/" => {ret 200 {x:[1,2][2..1]}}}`, "E034"},
	} {
		_, err := analyze(tc.src)
		if d, ok := err.(*diag.Error); !ok || d.Code != tc.code {
			t.Errorf("%s: %v want %s", tc.src, err, tc.code)
		}
	}
}
