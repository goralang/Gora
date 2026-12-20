package value

import (
	_ "embed"
	"strings"
)

//go:embed value.go
var source string

//go:embed containers.go
var containers string

// Source supplies the same implementations to standalone services and CLI tools.
func Source() string {
	_, body, ok := strings.Cut(source, "// BEGIN SHARED VALUES")
	if !ok {
		panic("missing shared value source marker")
	}
	_, extra, ok := strings.Cut(containers, "// BEGIN SHARED VALUES")
	if !ok {
		panic("missing shared containers source marker")
	}
	return body + extra
}
