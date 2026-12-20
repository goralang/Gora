package sema

import (
	"reflect"
	"testing"

	"github.com/goralang/Gora/internal/diag"
)

func TestResults(t *testing.T) {
	service, err := analyze(`
 find(id)=>{
  if id==1 {ret ok({id:id,name:"Gora"})}
  ret err("missing")
 }
 label(id)=>{
  let~ text="unknown"
  find(id) ? {
   err(e)=>{text=e}
   ok(u)=>{text=u.name}
  }
  ret text
 }
 app 80 {
  GET "/" => {
   let res=find(1)
   res ? {
    ok(u)=>ret 200 u
    err(e)=>ret 500 {bad:1/0}
   }
  }
  GET "/missing" => {
   find(2) ? {
    err(e)=>ret 404 {error:e,first:label(1),second:label(2)}
    ok(u)=>ret 200 u
   }
  }
  GET "/nested" => {
   let x="outer"
   ok(0) ? {
    ok(x)=>{
     ok(x==0) ? {ok(b)=>ret 200 {zero:b} err(e)=>ret 500 {}}
    }
    err(e)=>{}
   }
   ret 400 {text:x}
  }
 }`)
	if err != nil {
		t.Fatal(err)
	}
	want := []Route{
		{Path: "/", Status: 200, Body: map[string]any{"name": "Gora", "id": int64(1)}},
		{Path: "/missing", Status: 404, Body: map[string]any{"error": "missing", "first": "Gora", "second": "missing"}},
		{Path: "/nested", Status: 200, Body: map[string]any{"zero": true}},
	}
	if !reflect.DeepEqual(service.Routes, want) {
		t.Fatalf("%+v", service)
	}
}

func TestResultDiagnostics(t *testing.T) {
	for _, tc := range []struct{ body, code string }{
		{`ok(1) ? {ok(x)=>ret 200 {}}`, "E024"},
		{`ok(1) ? {err(e)=>{} err(f)=>{}}`, "E025"},
		{`ok(1) ? {ok(x)=>{} err(e)=>{} ok(y)=>{}}`, "E025"},
		{`1 ? {ok(x)=>ret 200 {} err(e)=>ret 400 {}}`, "E026"},
		{`let r=err(42) ret 200 {}`, "E027"},
		{`ret 200 ok(1)`, "E028"},
		{`let user={name:"Gora"} ret 200 {id:user.id}`, "E029"},
		{`ok() ? {ok(x)=>ret 200 {} err(e)=>ret 400 {}}`, "E022"},
		{`let r=err("a","b") ret 200 {}`, "E022"},
		{`ok(1) ? {ok(x)=>{} err(e)=>{}} ret 200 {n:x}`, "E011"},
		{`ok(1) ? {ok(x)=>ret 200 {} err(e)=>ret 400 {n:x}}`, "E011"},
		{`ok(1) ? {ok(x)=>{x=2 ret 200 {}} err(e)=>ret 400 {}}`, "E013"},
		{`ok(1) ? {ok(x)=>ret 200 {} err(e)=>{}}`, "E020"},
		{`ok(1) ? {ok(x)=>ret 200 {} err(e)=>ret 400 {}} ret 200 {}`, "E023"},
		{`ret 200 {x:ok({})==ok({})}`, "E014"},
		{`ret 200 {x:ok(1)}`, "E014"},
		{`ret 200 {x:{a:1}}`, "E014"},
	} {
		_, err := analyze(`app 80 {GET "/" => {` + tc.body + `}}`)
		d, ok := err.(*diag.Error)
		if !ok || d.Code != tc.code {
			t.Errorf("%s: got %v, want %s", tc.body, err, tc.code)
		}
	}
}

func TestMutablePayload(t *testing.T) {
	service, err := analyze(`app 80 { GET "/" => {
 let~ data={old:1}
 data={name:"Gora"}
 let~ res=ok(1)
 res=ok(data)
 res ? {
 ok(u)=>ret 200 {name:u.name, copy:data.name}
 err(e)=>ret 500 {error:e}
 }
 }}`)
	if err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(service.Routes[0].Body, map[string]any{"name": "Gora", "copy": "Gora"}) {
		t.Fatal(service)
	}
}
