package parser

import (
	"strings"
	"testing"
)

func TestViewSyntax(t *testing.T) {
	src := `view greeting => "<b>{{.name}}</b>"
app 80 {GET "/" => {ret 200 view greeting, {name: "Gora"}}}`
	app, err := Parse(src)
	if err != nil {
		t.Fatal(err)
	}
	if len(app.Views) != 1 {
		t.Fatal(app.Views)
	}
	decl := app.Views[0]
	ret := app.Routes[0].Body.Statements[0].Return
	if decl.Name.Offset != strings.Index(src, "greeting") || decl.HTML.Offset != strings.Index(src, `"<b>`) ||
		ret.View == nil || ret.View.Offset != strings.LastIndex(src, "greeting") || ret.HTML != nil ||
		ret.Value.Fields[0].Offset != strings.Index(src, "name:") {
		t.Fatalf("bad source positions: %+v %+v", decl, ret)
	}
	for _, bad := range []string{
		`view hello => user app 1 {GET "/" => {ret 200 view hello}}`,
		`view hello => "a"+"b" app 1 {GET "/" => {ret 200 view hello}}`,
		`app 1 {GET "/" => {ret 200 view "hello"}}`,
		`app 1 {GET "/" => {ret 200 view hello, data}}`,
		`app 1 {GET "/" => {ret 200 view hello, {a:1,a:2}}}`,
		`app 1 {GET "/" => {ret 204 view hello}}`,
		`app 1 {GET "/" => {ret 200 view hello()}}`,
		`main() => {ret view hello}`,
	} {
		if _, err := Parse(bad); err == nil {
			t.Errorf("unexpected success: %s", bad)
		}
	}
}
