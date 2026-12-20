package sema

import (
	"strings"
	"testing"

	"github.com/goralang/Gora/internal/diag"
	"github.com/goralang/Gora/internal/modules"
)

func TestDictionaryErrors(t *testing.T) {
	for _, tc := range []struct{ body, code string }{
		{`let x=d.new() x["a"]=1`, "E013"},
		{`global["a"]=1`, "E017"},
		{`missing["a"]=1`, "E011"},
		{`let~ x=d.new() go { x["a"]=1 }`, "E037"},
		{`let~ x=d.new() x[1]=1`, "E014"},
		{`let~ x=d.new() x["a"]=ok(1)`, "E014"},
		{`let~ x=d.new() x[]=1`, "E014"},
		{`let~ x={a:1} x["a"]=1`, "E014"},
		{`let~ x=[1] x["a"]=2`, "E014"},
		{`let x=d.new()[false]`, "E014"},
		{`let x=d.new()[..]`, "E014"},
		{`let x=d.new().field`, "E014"},
		{`let x=d.has(d.new(),none)`, "E014"},
		{`let x=d.keys({})`, "E014"},
		{`let x=d.new(1)`, "E022"},
		{`let x=d.has(d.new())`, "E022"},
		{`let x=d.keys()`, "E022"},
		{`let x=d.remove(d.new(),"a")`, "E083"},
		{`let x=new()`, "E021"},
		{`let x={name:d.new()}`, "E014"},
		{`let x={name:[[d.new()]]}`, "E014"},
		{`let~ x=d.new() loop k in split("` + strings.Repeat("k", 1024) + `","") {x[k]="` + strings.Repeat("v", 16384) + `"}`, "E018"},
	} {
		src := `import d "std/dict" let~ global=d.new() app 80 { GET "/" => {` + tc.body + ` ret 200 {}} }`
		build, err := modules.LoadSource("main.gr", src)
		if err != nil {
			t.Fatal(err)
		}
		_, err = Check(build.App)
		if d, ok := err.(*diag.Error); !ok || d.Code != tc.code {
			t.Errorf("%.80s: %v, want %s", tc.body, err, tc.code)
		}
	}
}
