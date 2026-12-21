package sema

import (
	"github.com/goralang/Gora/internal/ast"
	"github.com/goralang/Gora/internal/value"
)

var effects = map[string]int{
	"std/data.kind": 1, "std/data.encode": 1, "std/data.decode_string": 1, "std/data.render_html": 2,
	"std/fs.read_local": 2, "std/fs.read_tree": 3,
	"read_file": 1, "write_file": 2, "args": 0, "exit": 1, "print": -1,
	"std/io.write_stdout": 1, "std/io.write_stderr": 1,
	"std/fs.read_lines": 1, "std/fs.write_lines": 2,
}

// byte_len was a legal function and type name before v0.5.0. Its built-in
// meaning is a fallback when the program has no such declaration.
func reservedBuiltin(name string) bool {
	return name != "byte_len" && builtin(name)
}

func builtin(name string) bool {
	_, pure := value.Arity[name]
	_, effect := effects[name]
	return pure || effect
}

func (s scope) builtinCall(e *ast.Expr, op string, depth int) (any, error) {
	name := e.Text
	if e.Qualifier != "" {
		name = e.Qualifier + "." + name
	}
	e.Builtin = op
	count, runtime := effects[op]
	if !runtime {
		count = value.Arity[op]
	}
	if count >= 0 && len(e.Args) != count {
		return nil, problem("E022", e.Offset, name)
	}
	args := make([]any, len(e.Args))
	for i, arg := range e.Args {
		v, err := s.eval(arg, depth+1)
		if err != nil {
			return nil, err
		}
		args[i] = v
	}
	if runtime {
		s.app.Runtime = true
		if s.app.Port != nil {
			// Only these runtime effects are available in HTTP handlers.
			if !s.checking || (op != "print" && op != "read_file" && op != "write_file") {
				return nil, problem("E044", e.Offset, name)
			}
			if (e.Text == "read_file" || e.Text == "write_file") && e.Args[0].Text[0] != '"' {
				return nil, problem("E045", e.Offset, "")
			}
		}
		switch op {
		case "std/data.kind":
			return "", nil
		case "args":
			return []any{}, nil
		case "print":
			return nil, nil
		case "exit":
			if _, ok := args[0].(int64); !ok && args[0] != nil {
				return nil, problem("E014", e.Offset, e.Text)
			}
			return nil, nil
		default:
			for i, v := range args {
				_, valid := v.(string)
				if op == "std/data.encode" {
					continue
				}
				if op == "std/data.render_html" && i == 1 {
					_, valid = v.(*value.Dictionary)
				}
				if op == "std/fs.write_lines" && i == 1 || op == "std/fs.read_tree" && i == 2 {
					// Element errors belong to the runtime err branch.
					_, valid = v.([]any)
				}
				if !valid && v != nil {
					return nil, problem("E014", e.Args[i].Offset, name)
				}
			}
			kind := "string"
			switch op {
			case "write_file", "std/fs.write_lines", "std/io.write_stdout", "std/io.write_stderr":
				kind = "none"
			case "std/fs.read_tree":
				kind = "[]array"
			case "std/fs.read_lines":
				kind = "[]string" // internal only, cannot collide with a record name
			}
			return result{signature: &ast.ResultType{OK: kind, Err: "string"}}, nil
		}
	}
	v, code := value.Apply(op, args, s.checking, s.budget)
	if code != "" {
		return nil, problem(code, e.Offset, name)
	}
	if !s.checking {
		switch out := v.(type) {
		case string:
			s.budget -= len(out)
		case []any:
			if err := s.chargeArray(out, e.Offset); err != nil {
				return nil, err
			}
		}
		if s.budget < 0 {
			return nil, problem("E018", e.Offset, "")
		}
	}
	return v, nil
}

func (s scope) record(e *ast.Expr, typ *recordType, depth int) (any, error) {
	obj := *e
	if e.Args != nil {
		if len(e.Args) != len(typ.Fields) {
			return nil, problem("E022", e.Offset, e.Text)
		}
		for i, arg := range e.Args {
			obj.Fields = append(obj.Fields, ast.Field{Key: typ.Fields[i].Name, Value: arg})
		}
	} else {
		present := make(map[string]bool, len(e.Fields))
		for _, field := range e.Fields {
			if _, ok := typ.kinds[field.Key]; !ok {
				return nil, problem("E042", field.Value.Offset, field.Key)
			}
			present[field.Key] = true
		}
		for _, field := range typ.Fields {
			if !present[field.Name] {
				return nil, problem("E041", e.Offset, field.Name)
			}
		}
	}
	fields, err := s.object(&obj, depth, typ.kinds)
	if err != nil {
		return nil, err
	}
	return value.Record{Name: typ.shape.Name, Fields: fields}, nil
}
