// Package formatter normalizes whitespace without reconstructing literal text.
package formatter

import (
	"fmt"
	"strings"

	"github.com/goralang/Gora/internal/lexer"
	"github.com/goralang/Gora/internal/parser"
)

func spaced(prev, cur lexer.Token, layout *parser.Layout) bool {
	if layout.Tight[cur.Offset] || layout.Prefix[prev.Offset] {
		return false
	}
	switch cur.Text {
	case ",", ":", ")", "]", ".", "..", "~":
		return false
	case "}":
		return prev.Text != "{"
	}
	switch prev.Text {
	case "(", "[", ".", "..":
		return false
	}
	return true
}

type printer struct {
	strings.Builder
	depth    int
	newlines int
}

func (p *printer) write(s string, space bool) {
	if p.newlines > 0 {
		if p.Len() > 0 {
			p.WriteString(strings.Repeat("\n", min(2, p.newlines)))
		}
		p.WriteString(strings.Repeat("    ", p.depth))
	} else if space && p.Len() > 0 {
		p.WriteByte(' ')
	}
	p.WriteString(s)
	p.newlines = 0
}

// Comments lie between lexer tokens. Never search inside quoted strings.
func (p *printer) gap(s string) {
	for len(s) > 0 {
		line, rest, found := strings.Cut(s, "\n")
		if comment := strings.Trim(line, " \t\r"); comment != "" {
			p.write(comment, true)
		}
		if !found {
			break
		}
		p.newlines++
		s = rest
	}
}

func Source(src string) (string, error) {
	tokens, layout, err := parser.Formatting(src)
	if err != nil {
		return "", err
	}
	var p printer
	var prev lexer.Token
	end := 0
	for _, tok := range tokens {
		p.gap(src[end:tok.Offset])
		if tok.Text == "" {
			break
		}
		switch tok.Text {
		case "}", "]", ")":
			p.depth--
		}
		if layout.Line[tok.Offset] && !(tok.Text == "}" && prev.Text == "{") {
			p.newlines = max(1, p.newlines)
		}
		p.write(tok.Text, spaced(prev, tok, layout))
		switch tok.Text {
		case "{", "[", "(":
			p.depth++
		}
		end = tok.Offset + len(tok.Text)
		prev = tok
	}
	p.WriteByte('\n')
	result := p.String()
	// A spacing change must never turn two operators into a different token.
	after, err := lexer.Scan(result)
	if err != nil || len(after) != len(tokens) {
		return "", fmt.Errorf("formatting changed tokens")
	}
	for i, tok := range tokens {
		if tok.Text != after[i].Text {
			return "", fmt.Errorf("formatting changed token at byte %d", tok.Offset)
		}
	}
	return result, nil
}
