package parser

import (
	"github.com/goralang/Gora/internal/diag"
	"testing"
)

func TestDiagnostics(t *testing.T) {
	for _, tc := range []struct{ src, code string }{
		{"@", "E001"},
		{`main()=>{let n=d[]}`, "E005"},
		{`main()=>{d[] ? {}}`, "E005"},
		{`main()=>{d[][]=2}`, "E005"},
		{`main()=>{d[1][]=2}`, "E005"},
		{`main()=>{let~ d[]=1}`, "E005"},
		{`main()=>{d[a][b] = 1}`, "E005"},
		{`main()=>{d[a..b] = 1}`, "E005"},
		{`main()=>{d()[a] = 1}`, "E005"},
		{`main()=>{let d[a] = 1}`, "E005"},
		{`f():int=>1 main()=>{}`, "E005"},
		{`f():result[,string]=>ok(1) main()=>{}`, "E005"},
		{`f():result[int]=>ok(1) main()=>{}`, "E005"},
		{`f():result[int,]=>ok(1) main()=>{}`, "E005"},
		{`f():result[int,string=>ok(1) main()=>{}`, "E003"},
		{`type Span { start: } main()=>{}`, "E005"},
		{`type Span { start: 1 } main()=>{}`, "E005"},
		{`type Span { start: int, start: string } main()=>{}`, "E010"},
		{"app 80 {GET \"/", "E002"},
		{`app 80 {GET "/" => {ret 200 {}}`, "E003"},
		{`app 80 {GET "/" => {ret 200 {}}} app`, "E004"},
		{`app 80 {GET "/" {ret 200 {}}}`, "E005"},
		{"app 65536", "E006"},
		{"app 0", "E006"},
		{`app 80 {GET "/a//b"`, "E007"},
		{`app 80 {GET "/" => {ret 204 {}}}`, "E008"},
		{`app 80 {GET "/" => {ret 200 {}} GET "/"`, "E009"},
		{`app 80 {GET "/" => {ret 200 {x:"a",x:"b"}}}`, "E010"},
		{`app 80 {GET "/" => {ret 200 {x:null}}}`, "E005"},
	} {
		_, err := Parse(tc.src)
		d, ok := err.(*diag.Error)
		if !ok || d.Code != tc.code {
			t.Errorf("%s: got %v, want %s", tc.src, err, tc.code)
		}
	}
}

func TestIndexStatement(t *testing.T) {
	app, err := Parse(`main()=>{x[k]=1 x[k] ? {ok(v)=>{print(v)} err(e)=>{print(e)}}}`)
	if err != nil {
		t.Fatal(err)
	}
	stmts := app.Functions[0].Body.Statements
	if len(stmts) != 2 || stmts[0].Name != "x" || stmts[0].Index.Text != "k" || stmts[1].Match == nil {
		t.Fatalf("unexpected statements: %+v", stmts)
	}
}

func FuzzParse(f *testing.F) {
	f.Add(`app 65535 {GET "/a/b" => {ret 200 {x:"中文"}}}`)
	f.Add(`abs(x)=>{if x<0 {ret -x} else {ret x}} app 80 {GET "/" => {ret 200 {n:abs(-1)}}}`)
	f.Add(`app 80 {GET "/" => {ok({n:0}) ? {ok(u)=>ret 200 u err(e)=>ret 404 {error:e}}}}`)
	f.Add(`app 80 {GET "/" => {let c=chan() go {loop x in [1,2] {c <- x} close(c)} ret 200 {n:<-c}}}`)
	f.Add(`type Text {v} main()=>{let t=Text{v:"中文😀"} print(t.v[1..],none)}`)
	f.Fuzz(func(t *testing.T, s string) {
		if _, err := Parse(s); err != nil {
			err.(*diag.Error).Render("test.gr", s, "zh")
		}
	})
}
