package value

import (
	_ "embed"
	"strings"
)

//go:embed value.go
var source string

// Source supplies the same implementations to standalone services and CLI tools.
func Source() string {
	_, body, ok := strings.Cut(source, "// BEGIN SHARED VALUES")
	if !ok {
		panic("missing shared value source marker")
	}
	return body
}
