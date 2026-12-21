package main

import (
	_ "embed"
	"fmt"
	"runtime"
	"runtime/debug"
	"strings"
)

//go:embed VERSION
var target string

// The packaging script sets these when building an archive.
var version, revision string

func developmentVersion(base, rev string, dirty bool) string {
	v := base + "-dev"
	if rev != "" && rev != "unknown" {
		v += "+g" + rev[:min(12, len(rev))]
		if dirty {
			v += ".dirty"
		}
	}
	return v
}

func versionString() string {
	v, rev := version, revision
	dirty := false
	if rev == "" {
		rev = "unknown"
		if info, ok := debug.ReadBuildInfo(); ok {
			for _, s := range info.Settings {
				switch s.Key {
				case "vcs.modified":
					dirty = s.Value == "true"
				case "vcs.revision":
					rev = s.Value
				}
			}
		}
	}
	if v == "" {
		v = developmentVersion(strings.TrimSpace(target), rev, dirty)
	}
	return fmt.Sprintf("gorac %s (%s, %s, %s/%s)", v, rev[:min(12, len(rev))], runtime.Version(), runtime.GOOS, runtime.GOARCH)
}
