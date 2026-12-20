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

func versionString() string {
	v, rev := version, revision
	if v == "" {
		v = strings.TrimSpace(target) + "-dev"
	}
	if rev == "" {
		rev = "unknown"
		if info, ok := debug.ReadBuildInfo(); ok {
			for _, s := range info.Settings {
				if s.Key == "vcs.revision" {
					rev = s.Value
				}
			}
		}
	}
	return fmt.Sprintf("gorac %s (%s, %s, %s/%s)", v, rev[:min(12, len(rev))], runtime.Version(), runtime.GOOS, runtime.GOARCH)
}
