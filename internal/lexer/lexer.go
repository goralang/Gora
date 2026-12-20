// Package lexer scans the supported Gora subset.
package lexer

import (
	"encoding/json"
	"strings"
	"unicode/utf8"

	"github.com/goralang/Gora/internal/diag"
)

type Token struct {
	Text   string
	Offset int
}

func letter(c byte) bool { return c == '_' || 'a' <= c && c <= 'z' || 'A' <= c && c <= 'Z' }
func digit(c byte) bool  { return '0' <= c && c <= '9' }

func Scan(s string) ([]Token, error) {
	var tokens []Token
	for i := 0; i < len(s); {
		start := i
		c := s[i]
		switch {
		case strings.ContainsRune(" \t\r\n", rune(c)):
			i++
			continue
		case strings.HasPrefix(s[i:], "//"):
			for i < len(s) && s[i] != '\n' {
				i++
			}
			continue
		case strings.HasPrefix(s[i:], ".."), strings.HasPrefix(s[i:], "<-"), strings.HasPrefix(s[i:], "=>"), strings.HasPrefix(s[i:], "=="),
			strings.HasPrefix(s[i:], "!="), strings.HasPrefix(s[i:], "<="), strings.HasPrefix(s[i:], ">="):
			i += 2
		case strings.ContainsRune("{}[]:,()?.~=+-*/%<>", rune(c)):
			i++
		case letter(c):
			for i < len(s) && (letter(s[i]) || digit(s[i])) {
				i++
			}
		case digit(c):
			for i < len(s) && digit(s[i]) {
				i++
			}
		case c == '"':
			i++
			for i < len(s) && s[i] != '"' && s[i] != '\n' && s[i] != '\r' {
				if s[i] == '\\' && i+1 < len(s) && s[i+1] != '\n' && s[i+1] != '\r' {
					i++
				}
				i++
			}
			if i >= len(s) || s[i] != '"' {
				return nil, &diag.Error{Code: "E002", Offset: start}
			}
			i++
			if !utf8.ValidString(s[start:i]) || !json.Valid([]byte(s[start:i])) {
				return nil, &diag.Error{Code: "E004", Offset: start, Arg: s[start:i]}
			}
		default:
			r, _ := utf8.DecodeRuneInString(s[i:])
			return nil, &diag.Error{Code: "E001", Offset: i, Arg: string(r)}
		}
		tokens = append(tokens, Token{Text: s[start:i], Offset: start})
	}
	return append(tokens, Token{Offset: len(s)}), nil
}
