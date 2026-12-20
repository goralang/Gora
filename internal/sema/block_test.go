package sema

import (
	"reflect"
	"testing"

	"github.com/goralang/Gora/internal/diag"
)

func TestControlFlow(t *testing.T) {
	service, err := analyze(`
 let name = "global"
 let port = add(8000,80)
 add(a,b) => a+b
 get() => name
 fact(n) => {
   if n == 0 {ret 1}
   ret n * fact(n-1)
 }
 safe(x) => {
   if x == 0 {ret 0}
   ret 100/x
 }
 app port {
   GET "/" => {
     let name="local"
     let~ total=0
     if false {ret 500 {n:1/0}} else if true {
       let x=add(1,2)
       total=add(x,add(3,4))
       let name="inner"
     } else {total=99}
     ret 201 {local:name, global:get(), total:total, value:fact(5), zero:safe(0)}
   }
   GET "/other" => {
     if false {ret 200 {}} else {if true {ret 404 {}}}
     ret 500 {}
   }
 }`)
	if err != nil {
		t.Fatal(err)
	}
	want := map[string]any{"local": "local", "global": "global", "total": int64(10), "value": int64(120), "zero": int64(0)}
	if service.Port != 8080 || service.Routes[0].Status != 201 || service.Routes[1].Status != 404 || !reflect.DeepEqual(service.Routes[0].Body, want) {
		t.Fatalf("%+v", service)
	}
}

func TestFlowDiagnostics(t *testing.T) {
	for _, tc := range []struct{ decl, body, code string }{
		{"", "if true {ret 200 {}}", "E020"},
		{"", "if 1 {ret 200 {}} ret 400 {}", "E019"},
		{"", "if false {let x=bad} ret 200 {}", "E011"},
		{"", "if true {let x=1} ret 200 {x:x}", "E011"},
		{"", "if true {ret 200 {}} else {ret 401 {}} ret 200 {}", "E023"},
		{"", "if false {ret 200 {x:unknown()}} ret 200 {}", "E021"},
		{"f(x)=>x", "ret 200 {x:f()}", "E022"},
		{"f(x,x)=>x", "ret 200 {}", "E012"},
		{"f()=>1 f()=>2", "ret 200 {}", "E012"},
		{"f(x)=>{if x {ret 1}}", "ret 200 {}", "E020"},
		{"f(x)=>{x=2 ret x}", "ret 200 {}", "E013"},
		{"f(x)=>{if x {ret 1} ret 2}", "ret 200 {x:f(1)}", "E019"},
		{"f()=>f()", "ret 200 {x:f()}", "E018"},
		{"f()=>x", "let x=1 ret 200 {x:f()}", "E011"},
		{"let~ x=1 f()=>{x=2 ret x}", "ret 200 {}", "E017"},
		{"f()=>{ret 200 {}}", "ret 200 {}", "E005"},
		{"f()=>1", "ret f()", "E008"},
		{"f(x)=>x", "ret 200 {x:f(1}", "E003"},
	} {
		src := tc.decl + ` app 80 {GET "/" => { ` + tc.body + ` }}`
		_, err := analyze(src)
		d, ok := err.(*diag.Error)
		if !ok || d.Code != tc.code {
			t.Errorf("%s: got %v, want %s", src, err, tc.code)
		}
	}
}
