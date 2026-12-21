package main

import (
	"bytes"
	"regexp"
	"strings"
	"testing"
)

func TestVersionCLI(t *testing.T) {
	base := regexp.QuoteMeta(strings.TrimSpace(target))
	format := regexp.MustCompile("^gorac " + base + `-dev(\+g[0-9a-f]{12}(\.dirty)?)? \((unknown|[0-9a-f]{12}), .+, [^/]+/[^/]+\)\n$`)
	for _, arg := range []string{"version", "--version", "-v"} {
		var out, stderr bytes.Buffer
		if code := run([]string{arg}, &out, &stderr); code != 0 || stderr.Len() != 0 || !format.MatchString(out.String()) {
			t.Fatalf("%s: exit %d stdout %q stderr %q", arg, code, out.String(), stderr.String())
		}
	}
}

func TestDevelopmentVersion(t *testing.T) {
	for _, tt := range []struct {
		rev   string
		dirty bool
		want  string
	}{
		{"unknown", false, "v1.2.3-dev"},
		{"0123456789abcdef", false, "v1.2.3-dev+g0123456789ab"},
		{"0123456789abcdef", true, "v1.2.3-dev+g0123456789ab.dirty"},
	} {
		if got := developmentVersion("v1.2.3", tt.rev, tt.dirty); got != tt.want {
			t.Errorf("got %q, want %q", got, tt.want)
		}
	}
}
