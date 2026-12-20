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

// Resolve in declaration order for stable diagnostics. A type's shape shares
// its children's immutable maps, even when many fields have the same type.
func (p *program) resolveTypes() error {
	for _, typ := range p.app.Types {
		if _, exists := p.types[typ.Name]; exists || reservedBuiltin(typ.Name) {
			return problem("E012", typ.Offset, typ.Name)
		}
		p.types[typ.Name] = &recordType{Type: typ, kinds: make(map[string]string, len(typ.Fields))}
	}
	active := map[string]int{}
	var path []string
	var visit func(*recordType) error
	visit = func(t *recordType) error {
		if t.shape.Fields != nil {
			return nil
		}
		active[t.Name] = len(path)
		path = append(path, t.Name)
		fields := make(map[string]any, len(t.Fields))
		for _, f := range t.Fields {
			t.kinds[f.Name] = f.Kind
			v := fieldPlaceholder(f.Kind)
			if f.Kind != "" && v == nil {
				child := p.types[f.Kind]
				if child == nil {
					return problem("E070", f.KindOffset, f.Kind)
				}
				if start, ok := active[f.Kind]; ok {
					return problem("E072", f.KindOffset, strings.Join(append(path[start:], f.Kind), " -> "))
				}
				if err := visit(child); err != nil {
					return err
				}
				v = child.shape
			}
			fields[f.Name] = v
		}
		delete(active, t.Name)
		path = path[:len(path)-1]
		t.shape = value.Record{Name: t.Name, Fields: fields}
		return nil
	}
	for _, typ := range p.app.Types {
		if err := visit(p.types[typ.Name]); err != nil {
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
		} else if _, array := v.([]any); !array && !scalar(v) {
			return nil, problem("E014", field.Value.Offset, field.Key)
		}
		body[field.Key] = v
	}
	return body, nil
}
