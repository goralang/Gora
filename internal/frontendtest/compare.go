// Package frontendtest compares experimental frontend output with the Go
// scanner and parser. It is used by tests and benchmarks only.
package frontendtest

import (
	"bytes"
	"encoding/json"
	"fmt"
	"sort"
	"unicode/utf8"

	"github.com/goralang/Gora/internal/lexer"
)

func decode(data []byte, dst any) error {
	if !utf8.Valid(data) || !bytes.HasSuffix(data, []byte("\n")) || bytes.Count(data, []byte("\n")) != 1 {
		return fmt.Errorf("expected one LF-terminated UTF-8 line")
	}
	return json.Unmarshal(data, dst)
}

// CheckTokens checks every raw spelling and byte offset, including EOF.
func CheckTokens(tokens []lexer.Token, data []byte) error {
	var pairs [][]any
	if err := decode(data, &pairs); err != nil {
		return fmt.Errorf("tokens: %w", err)
	}
	if len(pairs) != len(tokens) {
		return fmt.Errorf("got %d tokens, want %d", len(pairs), len(tokens))
	}
	for i, tok := range tokens {
		pair := pairs[i]
		if len(pair) != 2 || pair[0] != tok.Text || pair[1] != float64(tok.Offset) {
			return fmt.Errorf("token %d: got %.120v, want [%.100q, %d]", i, pair, tok.Text, tok.Offset)
		}
	}
	return nil
}

// CheckAST compares with the Go parser before loading or name resolution.
// It counts JSON objects, omitting nulls but retaining zeroes and empty lists.
func CheckAST(root any, data []byte) (int, error) {
	var got any
	if err := decode(data, &got); err != nil {
		return 0, fmt.Errorf("AST: %w", err)
	}
	nodes := 0
	encoded, err := json.Marshal(root)
	if err != nil {
		return 0, err
	}
	var tree map[string]any
	if err := json.Unmarshal(encoded, &tree); err != nil {
		return 0, err
	}
	for _, k := range []string{"Path", "ID", "Builtins", "Libraries", "Runtime", "MainFallsThrough"} {
		delete(tree, k)
	}
	var visit func(any)
	visit = func(node any) {
		switch v := node.(type) {
		case map[string]any:
			nodes++
			for k, child := range v {
				switch k {
				case "Target", "Resolved", "Signature", "Builtin", "Concurrent":
					delete(v, k)
				default:
					if child == nil {
						delete(v, k)
					} else {
						visit(child)
					}
				}
			}
		case []any:
			for _, child := range v {
				visit(child)
			}
		}
	}
	visit(tree)
	if diff := difference(tree, got); diff != "" {
		return 0, fmt.Errorf("AST $%s", diff)
	}
	return nodes, nil
}

// Build the field path only on failure, even for a long left-associative chain.
func difference(want, got any) string {
	switch expected := want.(type) {
	case map[string]any:
		actual, ok := got.(map[string]any)
		if !ok {
			return fmt.Sprintf(": got %T, want object", got)
		}
		keys := make([]string, 0, len(expected))
		for k := range expected {
			keys = append(keys, k)
		}
		sort.Strings(keys)
		for _, k := range keys {
			if diff := difference(expected[k], actual[k]); diff != "" {
				return "." + k + diff
			}
		}
		for k := range actual {
			if _, ok := expected[k]; !ok {
				return fmt.Sprintf(".%s: unexpected field %.100v", k, actual[k])
			}
		}
	case []any:
		actual, ok := got.([]any)
		if !ok || len(expected) != len(actual) {
			return fmt.Sprintf(": got %T with %d elements, want array with %d", got, len(actual), len(expected))
		}
		for i, v := range expected {
			if diff := difference(v, actual[i]); diff != "" {
				return fmt.Sprintf("[%d]%s", i, diff)
			}
		}
	default:
		if want != got {
			return fmt.Sprintf(": got %.100v, want %.100v", got, want)
		}
	}
	return ""
}
