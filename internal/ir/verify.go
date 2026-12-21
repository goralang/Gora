package ir

import (
	"fmt"
	"maps"
	"strconv"

	"github.com/goralang/Gora/internal/value"
)

type symbol struct {
	module int
	name   string
}

type verifier struct {
	p        *Program
	calls    map[symbol]int
	records  map[symbol]map[string]string
	declared map[Slot]bool
}

type bindings map[Slot]bool // true if writable
type context struct{ globals, route, concurrent, worker, typed bool }

func invalid(at int, format string, args ...any) error {
	return fmt.Errorf("invalid Gora IR at byte %d: %s", at, fmt.Sprintf(format, args...))
}

// Verify checks the contract between lowering and all backends. This is
// an internal consistency check, not a loader for untrusted IR files.
func (p *Program) Verify() error {
	if p.Version != Version || p.Port < 0 || p.Port > 65535 {
		return invalid(0, "version or port")
	}
	v := verifier{p, make(map[symbol]int), make(map[symbol]map[string]string), make(map[Slot]bool)}
	modules := map[int]bool{}
	for _, m := range p.Modules {
		if m.ID < 0 || modules[m.ID] {
			return invalid(0, "duplicate or invalid module %d", m.ID)
		}
		modules[m.ID] = true
		for _, r := range m.Records {
			key := symbol{m.ID, r.Name}
			if r.Name == "" || r.Identity == "" || v.records[key] != nil {
				return invalid(0, "invalid record %q", r.Name)
			}
			fields := map[string]string{}
			for _, f := range r.Fields {
				if _, dup := fields[f.Name]; dup || f.Name == "" {
					return invalid(0, "invalid field %q", f.Name)
				}
				fields[f.Name] = f.Kind
			}
			v.records[key] = fields
		}
		for _, f := range m.Functions {
			key := symbol{m.ID, f.Name}
			if _, exists := v.calls[key]; exists || f.Name == "" || v.records[key] != nil {
				return invalid(f.At, "invalid function %q", f.Name)
			}
			v.calls[key] = len(f.Params)
		}
	}
	if !modules[0] {
		return invalid(0, "no entry module")
	}
	if p.Port == 0 {
		if n, ok := v.calls[symbol{0, "main"}]; !ok || n != 0 || len(p.Routes)+len(p.Statics)+len(p.Pages)+len(p.Origins) != 0 {
			return invalid(0, "invalid CLI entry")
		}
	}
	globals := bindings{}
	if _, err := v.block(p.Globals, globals, context{globals: true}); err != nil {
		return err
	}
	for slot := range globals {
		globals[slot] = false
	}
	for _, m := range p.Modules {
		for _, f := range m.Functions {
			env := bindings{}
			if m.ID == 0 {
				env = maps.Clone(globals)
			}
			for _, param := range f.Params {
				if err := v.bind(env, param, false, f.At); err != nil {
					return err
				}
			}
			if f.Result != nil && (f.Result.OK == "" || f.Result.Err == "") {
				return invalid(f.At, "incomplete result type")
			}
			stops, err := v.block(f.Body, env, context{typed: f.Result != nil})
			if err != nil {
				return err
			}
			if !stops {
				return invalid(f.At, "function %s falls through", f.Name)
			}
		}
	}
	for _, r := range p.Routes {
		if r.Pattern == "" {
			return invalid(0, "empty route")
		}
		if c := r.Constant; c != nil {
			if r.Request != 0 || r.Concurrent || len(r.Body) > 0 || !status(c.Status) || c.MIME == "" {
				return invalid(0, "invalid constant route %s", r.Pattern)
			}
			continue
		}
		env := maps.Clone(globals)
		if r.Request != 0 {
			if err := v.bind(env, r.Request, false, 0); err != nil {
				return err
			}
		}
		stops, err := v.block(r.Body, env, context{route: true, concurrent: r.Concurrent})
		if err != nil {
			return err
		}
		if !stops {
			return invalid(0, "route %s falls through", r.Pattern)
		}
	}
	return nil
}

func status(n int) bool { return n >= 200 && n <= 599 && n != 204 && n != 205 && n != 304 }

func (v *verifier) bind(env bindings, slot Slot, mutable bool, at int) error {
	if slot <= 0 || v.declared[slot] {
		return invalid(at, "invalid or duplicate slot %d", slot)
	}
	v.declared[slot] = true
	env[slot] = mutable
	return nil
}

func (v *verifier) block(b Block, env bindings, c context) (bool, error) {
	stops := false
	for _, s := range b {
		bad := func() (bool, error) { return false, invalid(s.At, "invalid %s statement", s.Op) }
		if (s.Page != 0 && s.Op != "render") ||
			(s.Status != 0 && s.Op != "respond" && s.Op != "render") ||
			(s.Alt != 0 && s.Op != "match") {
			return bad()
		}
		if stops || s.At < 0 {
			return bad()
		}
		if c.globals && s.Op != "let" && s.Op != "var" && s.Op != "set" {
			return bad()
		}
		if s.Op != "match" && s.Op != "if" && len(s.Else) > 0 {
			return bad()
		}
		if s.Op != "match" && s.Op != "if" && s.Op != "loop" && s.Op != "spawn" && len(s.Body) > 0 {
			return bad()
		}
		for _, arg := range s.Args {
			if err := v.expr(arg, env, c.concurrent, c.typed && s.Op == "return"); err != nil {
				return false, err
			}
		}
		n := 1
		switch s.Op {
		case "let", "var":
			if err := v.bind(env, s.Slot, s.Op == "var", s.At); err != nil {
				return false, err
			}
		case "store", "append", "set":
			if !env[s.Slot] {
				return bad()
			}
			if s.Op == "store" {
				n = 2
			}
		case "print":
			n = len(s.Args)
		case "exit":
			if v.p.Port != 0 {
				return bad()
			}
			stops = true
		case "return":
			if c.route {
				return bad()
			}
			stops = true
		case "respond", "render":
			if !c.route || c.worker || !status(s.Status) {
				return bad()
			}
			if s.Op == "render" && (s.Page <= 0 || s.Page > len(v.p.Pages)) {
				return bad()
			}
			stops = true
		case "send", "close":
			if !c.concurrent {
				return bad()
			}
			if s.Op == "send" {
				n = 2
			}
		case "spawn", "loop":
			inner := maps.Clone(env)
			next := c
			if s.Op == "loop" {
				if err := v.bind(inner, s.Slot, false, s.At); err != nil {
					return false, err
				}
			} else {
				if !c.concurrent || c.worker {
					return bad()
				}
				n = 0
				next.worker = true
				for slot, mutable := range inner {
					if mutable {
						delete(inner, slot)
					}
				}
			}
			if _, err := v.block(s.Body, inner, next); err != nil {
				return false, err
			}
		case "if", "match":
			yes, no := maps.Clone(env), maps.Clone(env)
			if s.Op == "match" {
				if err := v.bind(yes, s.Slot, false, s.At); err != nil {
					return false, err
				}
				if err := v.bind(no, s.Alt, false, s.At); err != nil {
					return false, err
				}
			}
			a, err := v.block(s.Body, yes, c)
			if err != nil {
				return false, err
			}
			b, err := v.block(s.Else, no, c)
			if err != nil {
				return false, err
			}
			stops = a && b
		default:
			return bad()
		}
		if n != len(s.Args) {
			return bad()
		}
	}
	return stops, nil
}

func (v *verifier) expr(e Expr, env bindings, concurrent, typed bool) error {
	height := 0
	for i, s := range e {
		bad := func() error { return invalid(s.At, "invalid %s %q with %d operands", s.Op, s.Text, s.N) }
		if (s.Slot != 0 && s.Op != "load") ||
			(s.Module != 0 && s.Op != "call" && s.Op != "record") ||
			(len(s.Fields) > 0 && s.Op != "record" && s.Op != "object") {
			return bad()
		}
		if s.At < 0 || s.N < 0 || s.N > height {
			return bad()
		}
		n := 0
		switch s.Op {
		case "none", "string":
		case "int":
			val, err := strconv.ParseInt(s.Text, 10, 64)
			if err != nil || strconv.FormatInt(val, 10) != s.Text {
				return bad()
			}
		case "bool":
			if s.Text != "true" && s.Text != "false" {
				return bad()
			}
		case "load":
			if _, ok := env[s.Slot]; !ok {
				return bad()
			}
		case "array":
			n = s.N
		case "chan", "receive":
			if !concurrent {
				return bad()
			}
			if s.Op == "receive" {
				n = 1
			}
		case "ok", "err":
			n = 1
		case "typed_err":
			if !typed || i != len(e)-1 {
				return bad()
			}
			n = 1
		case "field":
			if s.Text == "" {
				return bad()
			}
			n = 1
		case "index":
			if s.Text != "" {
				return bad()
			}
			n = 2
		case "slice":
			switch s.Text {
			case "":
				n = 1
			case "lo", "hi":
				n = 2
			case "both":
				n = 3
			default:
				return bad()
			}
		case "binary":
			switch s.Text {
			case "+", "-", "*", "/", "%", "<", ">", "<=", ">=", "==", "!=":
				n = 2
			default:
				return bad()
			}
		case "call":
			arity, ok := v.calls[symbol{s.Module, s.Text}]
			if !ok {
				return bad()
			}
			n = arity
		case "intrinsic":
			arity, ok := value.Arity[s.Text]
			if !ok {
				arity, ok = value.Effects[s.Text]
				if !ok || s.Text == "print" || s.Text == "exit" {
					return bad()
				}
				if v.p.Port != 0 && s.Text != "read_file" && s.Text != "write_file" {
					return bad()
				}
			}
			n = arity
		case "object", "record":
			if s.Op == "object" && s.Text != "" {
				return bad()
			}
			n = len(s.Fields)
			decl := v.records[symbol{s.Module, s.Text}]
			if s.Op == "record" && (decl == nil || len(decl) != n) {
				return bad()
			}
			seen := map[string]bool{}
			for _, f := range s.Fields {
				if f.Name == "" || seen[f.Name] {
					return bad()
				}
				seen[f.Name] = true
				if s.Op == "record" {
					if kind, ok := decl[f.Name]; !ok || kind != f.Kind {
						return bad()
					}
				} else if f.Kind != "" {
					return bad()
				}
			}
		default:
			return bad()
		}
		if n != s.N {
			return bad()
		}
		height += 1 - n
	}
	if height != 1 {
		return invalid(0, "expression leaves %d values", height)
	}
	return nil
}
