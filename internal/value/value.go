// Package value implements operations shared by constant folding and generated Go.
package value

import (
	"encoding/json"
	"io"
	"reflect"
	"strings"
	"unicode"
	"unicode/utf8"
)

// BEGIN SHARED VALUES

// pageBuffer limits the escaped output, including repeated substitutions.
// Keep the builder private so WriteString cannot bypass the limit.
type pageBuffer struct {
	limit int
	body  strings.Builder
}

func (b *pageBuffer) Write(data []byte) (int, error) {
	if len(data) > b.limit-b.body.Len() {
		return 0, io.ErrShortWrite
	}
	return b.body.Write(data)
}

// PageField records constraints inferred from all uses, including inactive
// branches. A positive weight denotes a list and bounds work per element.
type PageField struct {
	Name    string
	Boolean bool
	Weight  int
}

func (f PageField) Accepts(v any) bool {
	if f.Weight == 0 {
		if f.Boolean {
			_, ok := v.(bool)
			return ok
		}
		return IsScalar(v)
	}
	items, ok := v.([]any)
	if !ok {
		return false
	}
	for _, item := range items {
		if f.Boolean {
			if _, ok := item.(bool); !ok && item != nil {
				return false
			}
		} else if !IsScalar(item) {
			return false
		}
	}
	return true
}

// Charge all possible loops up front, including loops producing no bytes.
// Divide before multiplying so the check also works on 32-bit targets.
func WithinPageBudget(rules []PageField, fields map[string]any) bool {
	left := 1000000
	for _, rule := range rules {
		if rule.Weight == 0 {
			continue
		}
		items, ok := fields[rule.Name].([]any)
		if !ok || len(items) > left/rule.Weight {
			return false
		}
		left -= len(items) * rule.Weight
	}
	return true
}

// RenderPage accepts a precompiled html/template without requiring that
// package in services that only serve JSON.
func RenderPage(page interface{ Execute(io.Writer, any) error }, fields map[string]any, limit int) (string, error) {
	out := pageBuffer{limit: limit}
	if err := page.Execute(&out, fields); err != nil {
		return "", err
	}
	return out.body.String(), nil
}

// None is distinct from nil, which the compiler uses for an unknown type.
type None struct{}

func (None) MarshalJSON() ([]byte, error) { return []byte("null"), nil }
func (None) String() string               { return "none" }

type Record struct {
	Name   string
	Fields map[string]any
}

func (r Record) MarshalJSON() ([]byte, error) { return json.Marshal(r.Fields) }

// NestedJSON strips the type tags and computes the exact JSON length before
// expansion. Reuse each immutable field map, but count it at every reference.
// Flat records keep their original accounting. A negative size means overflow.
func NestedJSON(fields map[string]any) (map[string]any, int) {
	nested := false
	for _, v := range fields {
		if _, ok := v.(Record); ok {
			nested = true
			break
		}
	}
	if !nested {
		return fields, 0
	}
	type object struct {
		fields map[string]any
		size   int
	}
	const limit = 16 << 20
	// reflect.Value identifies a map without comparing its contents.
	seen := map[reflect.Value]object{}
	var expand func(map[string]any) object
	expand = func(src map[string]any) object {
		id := reflect.ValueOf(src)
		if obj, ok := seen[id]; ok {
			return obj
		}
		obj := object{fields: make(map[string]any, len(src)), size: 2}
		for name, v := range src {
			if len(obj.fields) > 0 {
				obj.size++
			}
			obj.size += len(name) + 3 // identifier, quotes and colon
			if child, ok := v.(Record); ok {
				sub := expand(child.Fields)
				if sub.size < 0 {
					return object{size: -1}
				}
				obj.fields[name] = sub.fields
				obj.size += sub.size
			} else {
				encoded, err := json.Marshal(v)
				if err != nil || len(encoded) > limit {
					return object{size: -1}
				}
				obj.fields[name] = v
				obj.size += len(encoded)
			}
			if obj.size > limit {
				return object{size: -1}
			}
		}
		seen[id] = obj
		return obj
	}
	obj := expand(fields)
	return obj.fields, obj.size
}

func SameKind(a, b any) bool {
	x, ok := a.(Record)
	if !ok {
		return true
	}
	y, ok := b.(Record)
	return ok && x.Name == y.Name
}

// ScalarType names the types permitted in field annotations. In particular,
// a user-defined record named "int" must never match an integer field.
func ScalarType(v any) string {
	switch v.(type) {
	case int64:
		return "int"
	case string:
		return "string"
	case bool:
		return "bool"
	}
	return ""
}

// MatchesType preserves nominal identity even for records named after scalars.
func MatchesType(v any, kind string) bool {
	switch kind {
	case "int", "string", "bool":
		return ScalarType(v) == kind
	default:
		r, ok := v.(Record)
		return ok && r.Name == kind
	}
}

func IsScalar(v any) bool {
	switch v.(type) {
	case nil, None, int64, bool, string:
		return true
	}
	return false
}

var Arity = map[string]int{
	"push": 2, "join": 2, "split": 2, "trim": 1, "lower": 1, "upper": 1,
	"contains": 2, "starts_with": 2, "ends_with": 2, "replace": 3,
	"is_alpha": 1, "is_digit": 1, "len": 1, "byte_len": 1,
	// A qualified key keeps rune_count available as a user-defined name.
	"std/text.rune_count": 1,
}

// Apply returns an error code so both callers can supply their own diagnostics.
// In checking mode nil inputs are unknown and no large output is allocated.
func Apply(name string, args []any, checking bool, limit int) (any, string) {
	count, known := Arity[name]
	if !known {
		return nil, "E021"
	}
	if len(args) != count {
		return nil, "E022"
	}
	first := args[0]
	if name == "len" {
		switch v := first.(type) {
		case string:
			return int64(utf8.RuneCountInString(v)), ""
		case []any:
			return int64(len(v)), ""
		case nil:
			if checking {
				return int64(0), ""
			}
		}
		return nil, "E014"
	}
	if name == "join" || name == "push" {
		xs, ok := first.([]any)
		if !ok && first != nil {
			return nil, "E014"
		}
		if name == "push" {
			if !IsScalar(args[1]) {
				return nil, "E014"
			}
			if checking {
				return []any{}, ""
			}
			if len(xs)+1 > limit/16 {
				return nil, "E018"
			}
			out := make([]any, len(xs)+1)
			copy(out, xs)
			out[len(xs)] = args[1]
			return out, ""
		}
		sep, ok := args[1].(string)
		if !ok && args[1] != nil {
			return nil, "E014"
		}
		parts := make([]string, len(xs))
		for i, x := range xs {
			str, ok := x.(string)
			if !ok && x != nil {
				return nil, "E014"
			}
			parts[i] = str
			limit -= len(str)
			if i > 0 {
				limit -= len(sep)
			}
			if limit < 0 {
				return nil, "E018"
			}
		}
		if checking {
			return "", ""
		}
		return strings.Join(parts, sep), ""
	}
	var str [3]string
	for i, v := range args {
		if v == nil && checking {
			continue
		}
		text, ok := v.(string)
		if !ok {
			return nil, "E014"
		}
		str[i] = text
	}
	a, b, c := str[0], str[1], str[2]
	switch name {
	case "std/text.rune_count":
		return int64(utf8.RuneCountInString(a)), ""
	case "byte_len":
		return int64(len(a)), ""
	case "is_alpha", "is_digit":
		r, n := utf8.DecodeRuneInString(a)
		if n == 0 || n != len(a) {
			return false, ""
		}
		if name == "is_alpha" {
			return unicode.IsLetter(r), ""
		}
		return unicode.IsDigit(r), ""
	case "contains":
		return strings.Contains(a, b), ""
	case "starts_with":
		return strings.HasPrefix(a, b), ""
	case "ends_with":
		return strings.HasSuffix(a, b), ""
	case "split":
		if checking {
			return []any{}, ""
		}
		if strings.Count(a, b)+1 > limit/16 {
			return nil, "E018"
		}
		parts := strings.Split(a, b)
		out := make([]any, len(parts))
		for i, v := range parts {
			out[i] = v
		}
		return out, ""
	}
	if checking {
		return "", ""
	}
	switch name {
	case "trim":
		return strings.TrimSpace(a), ""
	case "lower":
		return strings.ToLower(a), ""
	case "upper":
		return strings.ToUpper(a), ""
	case "replace":
		if len(c) > len(b) && strings.Count(a, b) > (limit-len(a))/(len(c)-len(b)) {
			return nil, "E018"
		}
		return strings.ReplaceAll(a, b, c), ""
	}
	return nil, "E021"
}

// Access uses half-open bounds. Omitted slice bounds are nil.
func Access(base, lo, hi any, slice, checking bool) (any, string) {
	if fields, ok := base.(Record); ok {
		base = fields.Fields
	}
	if fields, ok := base.(map[string]any); ok {
		key, valid := lo.(string)
		if slice || !valid && lo != nil {
			return nil, "E014"
		}
		if checking && (lo == nil || fields == nil) {
			return nil, ""
		}
		v, found := fields[key]
		if !found {
			return None{}, ""
		}
		return v, ""
	}
	if base == nil && checking {
		return nil, ""
	}
	text, isText := base.(string)
	xs, isList := base.([]any)
	if !isText && !isList {
		return nil, "E014"
	}
	start, ok := lo.(int64)
	if lo != nil && !ok {
		return nil, "E014"
	}
	end, ok := hi.(int64)
	if hi != nil && !ok {
		return nil, "E014"
	}
	if checking {
		if isText {
			return "", ""
		}
		if slice {
			return []any{}, ""
		}
		return nil, ""
	}
	size := int64(len(xs))
	if isText {
		size = int64(utf8.RuneCountInString(text))
	}
	if hi == nil {
		end = size
	}
	if start < 0 || start > end || end > size || !slice && start == size {
		return nil, "E034"
	}
	if isText {
		if !slice {
			end = start + 1
		}
		// Keep the UTF-8 bytes intact without allocating a rune array.
		begin, finish := len(text), len(text)
		var i int64
		for pos := range text {
			if i == start {
				begin = pos
			}
			if i == end {
				finish = pos
				break
			}
			i++
		}
		return text[begin:finish], ""
	}
	if slice {
		return xs[start:end:end], ""
	}
	return xs[start], ""
}
