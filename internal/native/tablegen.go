//go:build ignore

// Regenerate the shared Unicode data with go generate ./internal/native.
package main

import (
	"bytes"
	"fmt"
	"os"
	"unicode"
)

type properties struct {
	lower, upper rune
	alpha, digit bool
}

func main() {
	var b bytes.Buffer
	fmt.Fprintf(&b, "// Generated Unicode %s simple case and category ranges. DO NOT EDIT.\n", unicode.Version)
	b.WriteString("struct Range { int first, last, lower, upper; bool alpha, digit; };\n")
	b.WriteString("static constexpr Range ranges[] = {\n")
	var prev properties
	var start rune
	for r := rune(0); r <= unicode.MaxRune+1; r++ {
		cur := properties{unicode.ToLower(r) - r, unicode.ToUpper(r) - r, unicode.IsLetter(r), unicode.IsDigit(r)}
		if cur != prev {
			if prev != (properties{}) {
				fmt.Fprintf(&b, "{%d,%d,%d,%d,%t,%t},\n", start, r-1, prev.lower, prev.upper, prev.alpha, prev.digit)
			}
			prev, start = cur, r
		}
	}
	b.WriteString("{0x110000,0x110000,0,0,false,false}};\n")
	if err := os.WriteFile("unicode.hpp", b.Bytes(), 0644); err != nil {
		panic(err)
	}
}
