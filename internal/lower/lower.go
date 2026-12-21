// Package lower is the sole adapter from checked syntax to Gora IR.
package lower

import (
	"encoding/json"
	"maps"
	"slices"
	"strconv"

	"github.com/goralang/Gora/internal/ast"
	"github.com/goralang/Gora/internal/ir"
	"github.com/goralang/Gora/internal/sema"
)

type symbol struct {
	module int
	name   string
}

type builder struct {
	p       *ir.Program
	records map[symbol]ir.Record
	pages   map[*ast.Expr]int
	next    ir.Slot
}

type scope map[string]ir.Slot

func (b *builder) bind(env scope, name string) ir.Slot {
	b.next++
	env[name] = b.next
	return b.next
}

// Program takes a successful CheckDir result. All aliases and source-level
// constructor forms disappear here, before any backend is selected.
func Program(s *sema.Service) (*ir.Program, error) {
	app := s.Source
	p := &ir.Program{Version: ir.Version, Port: s.Port, Origins: slices.Clone(app.Origins)}
	if app.Port != nil {
		p.PortAt = app.Port.Offset
	}
	b := builder{p: p, records: make(map[symbol]ir.Record), pages: make(map[*ast.Expr]int)}
	modules := app.Modules()
	for _, m := range modules {
		mod := ir.Module{ID: m.ID, Path: m.Path}
		for _, t := range m.Types {
			rec := ir.Record{Name: t.Name, Identity: m.TypeName(t.Name)}
			for _, f := range t.Fields {
				rec.Fields = append(rec.Fields, ir.Field{Name: f.Name, Kind: f.Resolved})
			}
			b.records[symbol{m.ID, t.Name}] = rec
			mod.Records = append(mod.Records, rec)
		}
		p.Modules = append(p.Modules, mod)
	}
	globals := scope{}
	p.Globals = b.block(ast.Block{Statements: app.Globals}, globals, false)
	for i, m := range modules {
		mod := &p.Modules[i]
		for _, f := range m.Functions {
			env := scope{}
			if m.ID == 0 {
				env = maps.Clone(globals)
			}
			fn := ir.Function{Name: f.Name, At: f.Offset}
			for _, param := range f.Params {
				fn.Params = append(fn.Params, b.bind(env, param))
			}
			if r := f.Signature; r != nil {
				fn.Result = &ir.Signature{OK: r.OK, Err: r.Err}
			}
			fn.Body = b.block(f.Body, env, fn.Result != nil)
			if m.ID == 0 && fn.Name == "main" && app.MainFallsThrough {
				at := f.Body.End
				fn.Body = append(fn.Body, ir.Stmt{Op: "return", At: at, Args: []ir.Expr{{{Op: "none", At: at}}}})
			}
			mod.Functions = append(mod.Functions, fn)
		}
	}
	for _, page := range s.Pages {
		out := ir.Page{Pattern: page.Pattern}
		for _, f := range page.Fields {
			out.Fields = append(out.Fields, ir.Rule{Name: f.Name, Boolean: f.Boolean, Weight: f.Weight})
		}
		p.Pages = append(p.Pages, out)
		b.pages[page.Literal] = len(p.Pages)
	}
	for i, r := range app.Routes {
		route := ir.Route{Pattern: r.Pattern, Concurrent: r.Concurrent}
		if v := s.Routes[i]; v.Status != 0 {
			c := &ir.Response{Status: v.Status}
			if v.HTML != nil {
				c.MIME, c.Body = "text/html; charset=utf-8", *v.HTML
			} else {
				data, err := json.Marshal(v.Body)
				if err != nil {
					return nil, err
				}
				c.MIME, c.Body = "application/json; charset=utf-8", string(data)
			}
			route.Constant = c
		} else {
			env := maps.Clone(globals)
			if r.Request != "" {
				route.Request = b.bind(env, r.Request)
			}
			route.Body = b.block(r.Body, env, false)
		}
		p.Routes = append(p.Routes, route)
	}
	for _, mount := range s.Statics {
		out := ir.Mount{Pattern: mount.Pattern}
		for _, f := range mount.Files {
			out.Files = append(out.Files, ir.Asset{Name: f.Name, Data: []byte(f.Data)})
		}
		p.Statics = append(p.Statics, out)
	}
	return p, p.Verify()
}

func (b *builder) block(block ast.Block, env scope, typed bool) ir.Block {
	var out ir.Block
	for _, s := range block.Statements {
		v := ir.Stmt{At: s.Offset}
		arg := func(x *ast.Expr) { v.Args = append(v.Args, b.expr(env, x)) }
		switch {
		case s.Effect != nil:
			v.Op = s.Effect.Builtin
			for _, x := range s.Effect.Args {
				arg(x)
			}
		case s.Loop != nil:
			v.Op = "loop"
			arg(s.Value)
			child := maps.Clone(env)
			v.Slot = b.bind(child, s.Name)
			v.Body = b.block(*s.Loop, child, typed)
		case s.Go != nil:
			v.Op = "spawn"
			v.Body = b.block(*s.Go, maps.Clone(env), false)
		case s.Send != nil:
			v.Op = "send"
			arg(s.Send)
			arg(s.Value)
		case s.Close != nil:
			v.Op = "close"
			arg(s.Close)
		case s.Return != nil:
			r := s.Return
			arg(r.Value)
			v.Status = r.Status
			switch {
			case r.HTML != nil:
				v.Op = "render"
				v.Page = b.pages[r.HTML]
				if v.Page == 0 {
					// Literal-only templates need no runtime interpolation.
					b.p.Pages = append(b.p.Pages, ir.Page{Pattern: literal(r.HTML.Text)})
					v.Page = len(b.p.Pages)
					b.pages[r.HTML] = v.Page
				}
			case r.Status != 0:
				v.Op = "respond"
			default:
				v.Op = "return"
				e := v.Args[0]
				if typed && e[len(e)-1].Op == "err" {
					e[len(e)-1].Op = "typed_err"
				}
			}
		case s.Branch != nil:
			v.Op = "if"
			arg(s.Branch.Condition)
			v.Body = b.block(s.Branch.Then, maps.Clone(env), typed)
			v.Else = b.block(s.Branch.Else, maps.Clone(env), typed)
		case s.Match != nil:
			v.Op = "match"
			arg(s.Match.Value)
			for _, arm := range s.Match.Arms {
				child := maps.Clone(env)
				slot := b.bind(child, arm.Name)
				body := b.block(arm.Body, child, typed)
				if arm.Success {
					v.Slot, v.Body = slot, body
				} else {
					v.Alt, v.Else = slot, body
				}
			}
		default:
			v.Slot = env[s.Name]
			if s.Index != nil {
				arg(s.Index)
			}
			arg(s.Value)
			switch {
			case s.Declare:
				v.Op = "let"
				if s.Mutable {
					v.Op = "var"
				}
				v.Slot = b.bind(env, s.Name)
			case s.Append:
				v.Op = "append"
			case s.Index != nil:
				v.Op = "store"
			default:
				v.Op = "set"
			}
		}
		out = append(out, v)
	}
	return out
}

func literal(text string) string {
	var result string
	// The lexer and checker have already validated the literal.
	_ = json.Unmarshal([]byte(text), &result)
	return result
}

func (b *builder) expr(env scope, root *ast.Expr) ir.Expr {
	var out ir.Expr
	var visit func(*ast.Expr)
	visit = func(e *ast.Expr) {
		v := ir.Step{At: e.Offset}
		input := func(child *ast.Expr) { visit(child); v.N++ }
		switch {
		case e.Elements != nil:
			v.Op = "array"
			for _, a := range e.Elements {
				input(a)
			}
		case e.Index != nil || e.Slice:
			v.Op = "index"
			input(e.Left)
			if e.Index != nil {
				input(e.Index)
			}
			if e.End != nil {
				input(e.End)
			}
			if e.Slice {
				v.Op = "slice"
				switch {
				case e.Index != nil && e.End != nil:
					v.Text = "both"
				case e.Index != nil:
					v.Text = "lo"
				case e.End != nil:
					v.Text = "hi"
				}
			}
		case e.Text == "<-":
			v.Op = "receive"
			input(e.Right)
		case e.Args != nil || e.Fields != nil:
			for _, a := range e.Args {
				input(a)
			}
			for _, f := range e.Fields {
				input(f.Value)
			}
			rec, record := b.records[symbol{e.Target, e.Text}]
			switch {
			case e.Builtin != "":
				v.Op, v.Text = "intrinsic", e.Builtin
			case e.Text == "chan" || e.Text == "ok" || e.Text == "err":
				v.Op = e.Text
			case record || e.Fields != nil:
				v.Op = "object"
				if record {
					v.Op, v.Text, v.Module = "record", rec.Name, e.Target
				}
				if e.Args != nil {
					v.Fields = rec.Fields
				} else {
					for _, field := range e.Fields {
						f := ir.Field{Name: field.Key}
						for _, decl := range rec.Fields {
							if decl.Name == f.Name {
								f = decl
								break
							}
						}
						v.Fields = append(v.Fields, f)
					}
				}
			default:
				v.Op, v.Text, v.Module = "call", e.Text, e.Target
			}
		case e.Member != "":
			v.Op, v.Text = "field", e.Member
			input(e.Left)
		case e.Text == "none":
			v.Op = "none"
		case e.Right != nil:
			if e.Left == nil && e.Right.Text == "9223372036854775808" {
				v.Op, v.Text = "int", "-9223372036854775808"
				break
			}
			v.Op, v.Text = "binary", e.Text
			if e.Left != nil {
				input(e.Left)
			} else {
				out = append(out, ir.Step{Op: "int", At: e.Offset, Text: "0"})
				v.N++
			}
			input(e.Right)
		case e.Text[0] == '"':
			v.Op, v.Text = "string", literal(e.Text)
		case e.Text[0] >= '0' && e.Text[0] <= '9':
			n, _ := strconv.ParseInt(e.Text, 10, 64)
			v.Op, v.Text = "int", strconv.FormatInt(n, 10)
		case e.Text == "true" || e.Text == "false":
			v.Op, v.Text = "bool", e.Text
		default:
			v.Op, v.Slot = "load", env[e.Text]
		}
		out = append(out, v)
	}
	visit(root)
	return out
}
