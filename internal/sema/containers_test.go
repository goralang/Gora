package sema

import (
	"strings"
	"testing"

	"github.com/goralang/Gora/internal/diag"
)

func TestArrayWriteDiagnostics(t *testing.T) {
	for _, tc := range []struct{ src, code string }{
		{`let xs=[] xs[]=1`, "E013"},
		{`let xs=[1] xs[0]=1`, "E013"},
		{`global[]=1`, "E017"},
		{`let~ xs=[] go {xs[]=1}`, "E037"},
		{`let~ xs=[1] xs[-1]=2`, "E034"},
		{`let~ xs=[1] xs[len(xs)]=2`, "E034"},
		{`let~ xs=[] xs[0]=1`, "E034"},
		{`let~ xs=[] xs[false]=1`, "E014"},
		{`let~ xs="abc" xs[]="d"`, "E014"},
		{`let~ xs=[] xs[]=ok(1)`, "E014"},
		{`let~ xs=[] xs[]=chan()`, "E014"},
		{`let xs=[{name:"x"}]`, "E014"},
		{`let xs=push([],err("x"))`, "E014"},
		{`let xs=Legacy([[1]])`, "E014"},
		{`let xs=[1] let~ ys=xs ys[]=xs let s=join(ys,"")`, "E014"},
		{`let~ xs=[] loop n in split("` + strings.Repeat("x", 64) + `",""){ xs[] = xs }`, "E018"},
	} {
		_, err := analyze(`type Legacy{x} let~ global=[] app 80 {GET "/" => {` + tc.src + ` ret 200 {}}}`)
		if d, ok := err.(*diag.Error); !ok || d.Code != tc.code {
			t.Errorf("%s: %v, want %s", tc.src, err, tc.code)
		}
	}
}

func TestArrayDepth(t *testing.T) {
	for _, n := range []int{64, 65} {
		literal := strings.Repeat("[", n) + "1" + strings.Repeat("]", n)
		for _, src := range []string{
			`main()=>{let xs=` + literal + `}`,
			`app 80 {GET "/" => {let xs=` + literal + ` ret 200 {n:len(xs)}}}`,
			`app 80 {GET "/" => {let~ xs=[] loop k in split("` + strings.Repeat("k", n-1) + `","") {xs=[xs]} ret 200 {n:len(xs)}}}`,
		} {
			_, err := analyze(src)
			if n == 64 && err != nil || n == 65 && (err == nil || err.(*diag.Error).Code != "E018") {
				t.Errorf("depth %d: %v", n, err)
			}
		}
	}
}
