package sema

import (
	"reflect"
	"strings"
	"testing"

	"github.com/goralang/Gora/internal/diag"
	"github.com/goralang/Gora/internal/parser"
)

func analyze(s string) (*Service, error) {
	tree, err := parser.Parse(s)
	if err != nil {
		return nil, err
	}
	return Check(tree)
}

func TestBindings(t *testing.T) {
	service, err := analyze(`
 let~ port = 8000
 port = port + 80
 let label = "Gora"
 app port {
 GET "/" => {
 let label = label + "!"
 let~ a = 2
 a = a * 3 + 1
 ret 200 { msg:label, n:a, valid:a>=7, neg:-7/2, mod:-7%2, calc:(8-2)*2-3-1, min:-9223372036854775808 }
 }
 GET "/other" => {ret 200 {msg:label, ok: true != false}}
 }`)
	if err != nil {
		t.Fatal(err)
	}
	want := map[string]any{"msg": "Gora!", "n": int64(7), "valid": true, "neg": int64(-3), "mod": int64(-1), "calc": int64(8), "min": int64(-1 << 63)}
	if service.Port != 8080 || !reflect.DeepEqual(service.Routes[0].Body, want) || !reflect.DeepEqual(service.Routes[1].Body, map[string]any{"msg": "Gora", "ok": true}) {
		t.Fatalf("%+v", service)
	}
}

func TestErrors(t *testing.T) {
	for _, tc := range []struct{ src, code string }{
		{`let port="8080" app port {GET "/" => {ret 200 {}}}`, "E006"},
		{`let x=1 let x=2`, "E012"},
		{`let x=y let y=2`, "E011"},
		{`let x=0 x=1`, "E013"},
		{`let~ x=0 x="1"`, "E014"},
		{`let x=true+false`, "E014"},
		{`let x=1=="1"`, "E014"},
		{`let x=5/(3-3)`, "E015"},
		{`let x=2%0`, "E015"},
		{`let x=9223372036854775807+1`, "E016"},
		{`let x=-9223372036854775808/-1`, "E016"},
		{`let~ x=0 app 1 {GET "/" => {x=1 ret 200 {}}}`, "E017"},
		{`app 1 {GET "/" => {let x=2 ret 200 {}} GET "/b" => {ret 200 {x:x}}}`, "E011"},
		{"let x=" + strings.Repeat("1+", 300) + "1", "E018"},
		{`let x=(1+2`, "E003"},
	} {
		src := tc.src
		if !strings.Contains(src, "app ") {
			src += ` app 80 {GET "/" => {ret 200 {}}}`
		}
		_, err := analyze(src)
		d, ok := err.(*diag.Error)
		if !ok || d.Code != tc.code {
			t.Errorf("%s: got %v, want %s", tc.src, err, tc.code)
		}
	}
}

func TestRequestScope(t *testing.T) {
	for _, tc := range []struct{ body, code string }{
		{"ret 200 {id:q.unknown}", "E032"},
		{"let q=1 ret 200 {}", "E012"},
		{"q=3 ret 200 {}", "E013"},
		{"ret 200 {n:q.id+1}", "E014"},
		{"ret 200 q", "E028"},
	} {
		_, err := analyze(`app 80 {GET "/:id" (q) => {` + tc.body + `}}`)
		if d, ok := err.(*diag.Error); !ok || d.Code != tc.code {
			t.Errorf("%s: %v", tc.body, err)
		}
	}
}

// Only a caller bypassing the module loader can pass an unresolved import.
func TestUnresolvedImportDiagnostic(t *testing.T) {
	const source = "import m \"lib.gr\"\nmain()=>{}"
	_, err := analyze(source)
	d, ok := err.(*diag.Error)
	if !ok || d.Code != "E084" || d.Offset != strings.Index(source, "\"") {
		t.Fatalf("unexpected unresolved import diagnostic: %v", err)
	}
}
