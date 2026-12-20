package parser

import (
	"testing"

	"github.com/goralang/Gora/internal/diag"
)

func TestRoutePatterns(t *testing.T) {
	for _, tc := range []struct {
		paths []string
		code  string
	}{
		{[]string{"/user/:id", "/user/me", "/user/:id/post/:post"}, ""},
		{[]string{"/:json"}, "E030"},
		{[]string{"/:id/:id"}, "E030"},
		{[]string{"/:1id"}, "E030"},
		{[]string{"/user/:id", "/user/:name"}, "E031"},
		{[]string{"/:x/a", "/b/:y"}, "E031"},
		{[]string{"/:x", "/:x"}, "E009"},
		{[]string{"/user/{id}"}, "E007"},
	} {
		src := "app 80 {"
		for _, path := range tc.paths {
			src += ` GET "` + path + `" (req) => {ret 200 {}} `
		}
		_, err := Parse(src + "}")
		if tc.code == "" && err == nil {
			continue
		}
		if d, ok := err.(*diag.Error); !ok || d.Code != tc.code {
			t.Errorf("%v: got %v, want %s", tc.paths, err, tc.code)
		}
	}
}

func TestStaticPatterns(t *testing.T) {
	for _, tc := range []struct{ decl, code string }{
		{`static "/assets" => "web/assets"`, ""},
		{`static "/assets" => "web" GET "/assets/health" => {ret 200 {}}`, ""},
		{`static "/" => "public"`, "E007"},
		{`static "/:id" => "assets"`, "E007"},
		{`static "/files/" => "files"`, "E007"},
		{`static "/css" => "../css"`, "E048"},
		{`static "/css" => "/css"`, "E048"},
		{`static "/css" => dir`, "E048"},
		{`static "/css" => "a" static "/css" => "b"`, "E009"},
		{`static "/css" => "a" GET "/:dir/x" => {ret 200 {}}`, "E031"},
	} {
		_, err := Parse("app 80 {" + tc.decl + "}")
		if err == nil && tc.code == "" {
			continue
		}
		if d, ok := err.(*diag.Error); !ok || d.Code != tc.code {
			t.Errorf("%s: got %v, want %s", tc.decl, err, tc.code)
		}
	}
}
