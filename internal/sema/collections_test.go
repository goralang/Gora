package sema

import (
	"reflect"
	"testing"

	"github.com/goralang/Gora/internal/diag"
)

func TestArrays(t *testing.T) {
	service, err := analyze(`
 let numbers=[1,2,3]
 first(xs)=>{loop x in xs {ret x} ret 0}
 app 80 {
 GET "/" => {
  let~ sum=0
  loop n in numbers {sum=sum+n}
  ret 200 {sum:sum,n:len(numbers),a:first([]),b:first(numbers),last:numbers[len(numbers)-1],items:["Gora",true,4]}
 }
 }`)
	if err != nil {
		t.Fatal(err)
	}
	want := map[string]any{"sum": int64(6), "n": int64(3), "a": int64(0), "b": int64(1), "last": int64(3), "items": []any{"Gora", true, int64(4)}}
	if !reflect.DeepEqual(service.Routes[0].Body, want) {
		t.Fatal(service)
	}
}

func TestStringLoop(t *testing.T) {
	service, err := analyze(`
 first(s)=>{loop ch in s {ret ch} ret "empty"}
 app 80 {
 GET "/" => {
  let~ s="中😀e\u0301"
  let~ parts=[]
  loop ch in s {parts[]=ch s=""}
  ret 200 {parts:parts,first:first("😀x"),empty:first("")}
 }
 }`)
	if err != nil {
		t.Fatal(err)
	}
	want := map[string]any{"parts": []any{"中", "😀", "e", "\u0301"}, "first": "😀", "empty": "empty"}
	if !reflect.DeepEqual(service.Routes[0].Body, want) {
		t.Fatalf("unexpected string loop result: %#v", service.Routes[0].Body)
	}
}

func TestCollectionErrors(t *testing.T) {
	for _, tc := range []struct{ src, code string }{
		{`let x=[1,2`, "E003"},
		{`let x=[1][-1]`, "E034"},
		{`let x=[][0]`, "E034"},
		{`let x=[1]["0"]`, "E014"},
		{`let x=len(1)`, "E014"},
		{`let x=len()`, "E022"},
		{`loop n in 1 {}`, "E033"},
		{`loop ch in "" {let x=ch+1}`, "E014"},
		{`loop ch in "" {let x=missing}`, "E011"},
		{`loop n in [] {let x=missing}`, "E011"},
		{`loop n in [1] {} let x=n`, "E011"},
		{`let x=1 x <- 2`, "E035"},
		{`let x=<-1`, "E035"},
		{`close("x")`, "E035"},
		{`let ch=chan(2)`, "E022"},
		{`let~ n=1 go {n=2}`, "E037"},
		{`let~ n=1 go {let y=n}`, "E037"},
		{`go {ret 200 {}}`, "E038"},
		{`go {go {}}`, "E038"},
	} {
		_, err := analyze(`app 80 {GET "/" => {` + tc.src + ` ret 200 {}}}`)
		if d, ok := err.(*diag.Error); !ok || d.Code != tc.code {
			t.Errorf("%s: %v, want %s", tc.src, err, tc.code)
		}
	}
	for src, code := range map[string]string{
		`let ch=chan() app 80 {GET "/" => {ret 200 {}}}`:          "E036",
		`app 80 {POST "/" (q) => {go {let b=q.json} ret 200 {}}}`: "E039",
		`app 80 {GET "/" => {loop n in [1] {ret 200 {}}}}`:        "E020",
	} {
		_, err := analyze(src)
		if d, ok := err.(*diag.Error); !ok || d.Code != code {
			t.Errorf("%s: %v", src, err)
		}
	}
}
