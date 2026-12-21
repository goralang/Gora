package native

import _ "embed"

// Keep the seed and self-hosted compilers on a single Unicode version.
//
//go:generate go run tablegen.go
//go:embed unicode.hpp
var unicodeData string
