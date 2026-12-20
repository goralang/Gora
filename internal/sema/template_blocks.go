package sema

import (
	"strings"

	"github.com/goralang/Gora/internal/value"
)

// Only these actions reach html/template. Reject pipelines, function calls,
// variable declarations and access to arbitrary Go values.
func viewAction(action string) (op, name string, ok bool) {
	switch action {
	case "else", "end":
		return action, "", true
	}
	field := action
	for _, keyword := range []string{"if", "range"} {
		if rest, found := strings.CutPrefix(action, keyword+" "); found {
			op, field = keyword, rest
			break
		}
	}
	name, ok = strings.CutPrefix(field, ".")
	return op, name, ok && (name == "" || partName.MatchString(name))
}

type viewBlock struct {
	op      string
	at      int
	hasElse bool
}

// Check each fragment in isolation, then the expanded page. A component must
// never consume an enclosing template's else/end or introduce a nested range.
type viewBlocks struct {
	stack     []viewBlock
	listDepth int // one-based, zero outside a range
}

func (b *viewBlocks) item() bool { return b.listDepth > 0 && !b.stack[b.listDepth-1].hasElse }

func (b *viewBlocks) step(op string, at int) string {
	switch op {
	case "if", "range":
		if len(b.stack) >= 32 {
			return "E067"
		}
		if op == "range" && b.listDepth > 0 {
			return "E068"
		}
		b.stack = append(b.stack, viewBlock{op: op, at: at})
		if op == "range" {
			b.listDepth = len(b.stack)
		}
	case "else", "end":
		if len(b.stack) == 0 {
			return "E067"
		}
		top := &b.stack[len(b.stack)-1]
		if op == "else" {
			if top.hasElse {
				return "E067"
			}
			top.hasElse = true
		} else {
			if top.op == "range" {
				b.listDepth = 0
			}
			b.stack = b.stack[:len(b.stack)-1]
		}
	}
	return ""
}

// Collect constraints in first-use order. Repeated uses of a list contribute
// separately to the render budget, but the argument is evaluated only once.
func (p *pageTemplate) field(name, op string) (int, bool) {
	idx, seen := p.index[name]
	if !seen {
		idx = len(p.Fields)
		p.index[name] = idx
		p.Fields = append(p.Fields, value.PageField{Name: name})
	}
	rule := &p.Fields[idx]
	if seen && (op == "range") != (rule.Weight > 0) {
		return 0, false
	}
	if op == "range" {
		rule.Weight++
	}
	if op == "if" {
		rule.Boolean = true
	}
	return idx, true
}

type viewProblem func(pos int, code string) error

// The only edits to the pattern are '$' insertions immediately before a
// dot. Undo them on the error path before looking up the fragment location.
func (p *pageTemplate) sourceOffset(text string, pos int) int {
	if len(text) == len(p.Pattern) {
		return pos
	}
	src := 0
	for i := 0; i < pos && src < len(text); i++ {
		if p.Pattern[i] == text[src] {
			src++
		}
	}
	return src
}

func (p *pageTemplate) preparePattern(text string, named bool, invalid viewProblem) (int, error) {
	var blocks viewBlocks
	var pattern strings.Builder
	var last, start, list int
	for pos := 0; pos < len(text); {
		i := strings.Index(text[pos:], "{{")
		if i < 0 {
			break
		}
		last = pos + i
		action, _, closed := strings.Cut(text[last+2:], "}}")
		op, name, ok := viewAction(action)
		if !closed || !ok || (!named && (op != "" || name == "")) {
			return 0, invalid(last, "E046")
		}
		pos = last + len(action) + 4
		inList := blocks.item()
		if code := blocks.step(op, last); code != "" {
			return 0, invalid(last, code)
		}
		if op == "else" || op == "end" {
			continue
		}
		if inList {
			p.Fields[list].Weight++
		}
		if name == "" {
			if !inList || op == "range" {
				return 0, invalid(last, "E068")
			}
			if op == "if" {
				p.Fields[list].Boolean = true
			}
			continue
		}
		idx, valid := p.field(name, op)
		if !valid {
			return 0, invalid(last, "E069")
		}
		if op == "range" {
			list = idx
		}
		if inList {
			// Go's range changes dot. Keep named fields bound to the root
			// object, reserving bare dot for the current scalar element.
			dot := last + 2 + strings.IndexByte(action, '.')
			pattern.WriteString(text[start:dot])
			pattern.WriteByte('$')
			start = dot
		}
	}
	if n := len(blocks.stack); n > 0 {
		return 0, invalid(blocks.stack[n-1].at, "E067")
	}
	p.Pattern = text
	if start > 0 {
		pattern.WriteString(text[start:])
		p.Pattern = pattern.String()
	}
	return last, nil
}
