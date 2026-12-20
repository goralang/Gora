package sema

import (
	"strings"

	"github.com/goralang/Gora/internal/ast"
	"github.com/goralang/Gora/internal/diag"
	"github.com/goralang/Gora/internal/value"
)

type recordType struct {
	ast.Type
	kinds map[string]string
	shape value.Record
}

// References are resolved in the declaring file, not the caller. Imports have
// already been checked, while local declarations can still point forward.
func (p *program) resolveKind(n *namespace, name string, at int, public bool, unknown string) (string, error) {
	if name == "" || fieldPlaceholder(name) != nil {
		return name, nil
	}
	alias, member, qualified := strings.Cut(name, ".")
	if qualified {
		n = p.modules[n.imports[alias]]
		if n == nil {
			return "", problem("E082", at, alias)
		}
		name = member
	}
	typ := n.records[name]
	if qualified && (typ == nil || !typ.Public) {
		return "", problem("E085", at, alias+"."+member)
	}
	if typ == nil {
		return "", problem(unknown, at, name)
	}
	if public && !typ.Public {
		return "", problem("E086", at, name)
	}
	return typ.shape.Name, nil
}

func (p *program) signature(n *namespace, fn *ast.Function) error {
	if fn.Result == nil {
		return nil
	}
	sig := *fn.Result
	var err error
	sig.OK, err = p.resolveKind(n, sig.OK, sig.OKOffset, fn.Public, "E073")
	if err != nil {
		return err
	}
	if sig.Err != "string" && fieldPlaceholder(sig.Err) != nil {
		return problem("E073", sig.ErrOffset, sig.Err)
	}
	sig.Err, err = p.resolveKind(n, sig.Err, sig.ErrOffset, fn.Public, "E073")
	if err != nil {
		return err
	}
	fn.Signature = &sig
	return nil
}

// Resolve in declaration order for stable diagnostics. A type's shape shares
// its children's immutable maps, even when many fields have the same type.
func (p *program) resolveTypes(n *namespace) error {
	m := n.module
	for _, typ := range m.Types {
		id := m.TypeName(typ.Name)
		if p.types[id] != nil || reservedBuiltin(typ.Name) || n.imports[typ.Name] != nil {
			return problem("E012", typ.Offset, typ.Name)
		}
		record := &recordType{Type: typ, kinds: make(map[string]string, len(typ.Fields)), shape: value.Record{Name: id}}
		n.records[typ.Name] = record
		p.types[id] = record
	}
	active := map[string]int{}
	var path []string
	var visit func(*recordType) error
	visit = func(t *recordType) error {
		if t.shape.Fields != nil {
			return nil
		}
		id := t.shape.Name
		active[id] = len(path)
		path = append(path, id)
		fields := make(map[string]any, len(t.Fields))
		for i := range t.Fields {
			f := &t.Fields[i]
			kind, err := p.resolveKind(n, f.Kind, f.KindOffset, t.Public, "E070")
			if err != nil {
				return err
			}
			f.Resolved = kind
			t.kinds[f.Name] = kind
			v := fieldPlaceholder(kind)
			if kind != "" && v == nil {
				child := p.types[kind]
				if start, ok := active[kind]; ok {
					return problem("E072", f.KindOffset, strings.Join(append(path[start:], kind), " -> "))
				}
				if err := visit(child); err != nil {
					return err
				}
				v = child.shape
			}
			fields[f.Name] = v
		}
		delete(active, id)
		path = path[:len(path)-1]
		t.shape.Fields = fields
		return nil
	}
	for _, typ := range m.Types {
		if err := visit(n.records[typ.Name]); err != nil {
			return err
		}
	}
	return nil
}

func (p *program) placeholder(kind string) any {
	if v := fieldPlaceholder(kind); v != nil {
		return v
	}
	if t := p.types[kind]; t != nil {
		return t.shape
	}
	return nil
}

func fieldType(v any) string {
	switch x := v.(type) {
	case value.None:
		return "none"
	case []any:
		return "array"
	case *value.Dictionary:
		return "dictionary"
	case value.Record:
		return "record " + x.Name
	case result:
		return "result"
	case channel:
		return "channel"
	case requestFields:
		return "request"
	case map[string]any:
		return "object"
	}
	return value.ScalarType(v)
}

func fieldPlaceholder(kind string) any {
	switch kind {
	case "int":
		return int64(0)
	case "string":
		return ""
	case "bool":
		return false
	}
	return nil
}

func (s scope) object(e *ast.Expr, depth int, kinds map[string]string) (map[string]any, error) {
	body := make(map[string]any, len(e.Fields))
	for _, field := range e.Fields {
		v, err := s.eval(field.Value, depth+1)
		if err != nil {
			return nil, err
		}
		if kind := kinds[field.Key]; kind != "" {
			if s.checking && v == nil {
				v = s.placeholder(kind)
			} else if !value.MatchesType(v, kind) {
				return nil, &diag.Error{Code: "E071", Offset: field.Value.Offset, Arg: e.Text + "." + field.Key, Expected: kind, Actual: fieldType(v)}
			}
		} else if items, array := v.([]any); array {
			if !value.FieldArray(items, kinds != nil) {
				return nil, problem("E014", field.Value.Offset, field.Key)
			}
			v = value.Snapshot(items)
		} else if !scalar(v) {
			return nil, problem("E014", field.Value.Offset, field.Key)
		}
		body[field.Key] = v
	}
	return body, nil
}
