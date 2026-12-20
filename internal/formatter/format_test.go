package formatter

import (
	"strings"
	"testing"

	"github.com/goralang/Gora/internal/formatter/testcases"
)

func TestSource(t *testing.T) {
	for _, tc := range testcases.Cases {
		formatted, err := Source(tc.Source)
		if err != nil || formatted != tc.Want+"\n" {
			t.Errorf("got %q, %v; want %q", formatted, err, tc.Want)
		}
		again, err := Source(formatted)
		if err != nil || again != formatted {
			t.Errorf("not idempotent: %q, %v", again, err)
		}
	}
}

func FuzzFormat(f *testing.F) {
	f.Add("main()=>{print(1)}")
	f.Add("app 1{GET \"/\"=>{ret 200{a:\"//\"}}} // test")
	f.Fuzz(func(t *testing.T, s string) {
		formatted, err := Source(s)
		if err != nil {
			return
		}
		next, err := Source(formatted)
		if err != nil || formatted != next || !strings.HasSuffix(next, "\n") {
			t.Fatalf("%q => %q: %v", formatted, next, err)
		}
	})
}
