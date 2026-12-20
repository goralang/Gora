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
