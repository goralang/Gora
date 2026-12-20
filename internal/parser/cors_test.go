package parser

import (
	"reflect"
	"testing"

	"github.com/goralang/Gora/internal/diag"
)

func TestOrigins(t *testing.T) {
	app, err := Parse(`cors()=>1 app 80 {
		cors "HTTPS://Example.COM:443"
		GET "/" => {ret 200 {n:cors()}}
		cors "http://127.0.0.1:8080"
		cors "http://[::1]:80"
	}`)
	want := []string{"https://example.com", "http://127.0.0.1:8080", "http://[::1]"}
	if err != nil || !reflect.DeepEqual(app.Origins, want) {
		t.Fatalf("%+v, %v", app, err)
	}
	for _, raw := range []string{
		"*", "null", "https://*.example.org", "ftp://test", "http://", "https://host/", "https://user@host",
		"https://host?q", "https://host#", "http://user:pass@host", "http://host:", "http://host:65536", "http://127.1",
		"http://a..com", "http://K.com", "https://a,b", "http://bad host", "http://[::xyz]", "http://a\r\nX: z",
	} {
		if got := corsOrigin(raw); got != "" {
			t.Errorf("accepted %q as %q", raw, got)
		}
	}
	for _, tc := range []struct{ source, code string }{
		{`app 1 {cors "*"}`, "E051"},
		{`app 1 {cors origin}`, "E051"},
		{`app 1 {cors "https://host" cors "https://HOST:443"}`, "E052"},
		{`app 1 {cors "http://host"}`, "E005"},
	} {
		_, err := Parse(tc.source)
		if d, ok := err.(*diag.Error); !ok || d.Code != tc.code {
			t.Errorf("%s: %v", tc.source, err)
		}
	}
}
