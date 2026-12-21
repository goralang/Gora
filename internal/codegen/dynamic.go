package codegen

import (
	"bytes"
	_ "embed"
	"fmt"
	"strconv"
	"strings"

	"github.com/goralang/Gora/internal/ir"
	"github.com/goralang/Gora/internal/value"
)

//go:embed render.go.tmpl
var renderSource string

//go:embed tools.go.tmpl
var toolsSource string

var tools = map[string]string{
	"std/data.kind":          "dataKind",
	"std/data.encode":        "encodeJSON",
	"std/data.decode_string": "decodeString",
	"std/data.render_html":   "renderHTML",
	"std/fs.read_local":      "readLocal",
	"std/fs.read_tree":       "readTree",
}

//go:embed runtime.go.tmpl
var runtimeSource string

// A digit cannot start a source identifier, so module IDs cannot collide
// with functions or record constructors in the entry file.
func symbolName(id int, name string) string {
	if id == 0 {
		return name
	}
	return strconv.Itoa(id) + "_" + name
}

func expr(e ir.Expr) string { return ir.Fold(e, operation) }

func operation(s ir.Step, a []string) string {
	switch s.Op {
	case "none":
		return "None{}"
	case "int":
		return "int64(" + s.Text + ")"
	case "string":
		return strconv.Quote(s.Text)
	case "bool":
		return s.Text
	case "load":
		return fmt.Sprintf("v%d", s.Slot)
	case "binary":
		return fmt.Sprintf("c.binary(%q,%s,%s)", s.Text, a[0], a[1])
	case "array":
		return "c.array(" + strings.Join(a, ",") + ")"
	case "field":
		return fmt.Sprintf("c.field(%s,%q)", a[0], s.Text)
	case "index", "slice":
		lo, hi := ir.Bounds(s, a, "nil")
		return fmt.Sprintf("c.access(%s,%s,%s,%t)", a[0], lo, hi, s.Op == "slice")
	case "receive":
		return "c.receive(" + a[0] + ")"
	case "chan":
		return "newChannel()"
	case "ok":
		return "result{true,Snapshot(" + a[0] + ")}"
	case "err":
		return "makeError(" + a[0] + ")"
	case "typed_err":
		return "result{false," + a[0] + "}"
	case "object", "record":
		fields := make([]string, len(a))
		for i, f := range s.Fields {
			v := a[i]
			if s.Op == "object" {
				v = "c.item(" + v + ",false)"
			}
			fields[i] = strconv.Quote(f.Name) + ":" + v
		}
		obj := "map[string]any{" + strings.Join(fields, ",") + "}"
		if s.Op == "record" {
			return "c.record_" + symbolName(s.Module, s.Text) + "(" + obj + ")"
		}
		return obj
	case "call":
		return "c.fn_" + symbolName(s.Module, s.Text) + "(" + strings.Join(a, ",") + ")"
	case "intrinsic":
		list := strings.Join(a, ",")
		if fn := tools[s.Text]; fn != "" {
			return fn + "(" + list + ")"
		}
		switch s.Text {
		case "std/io.write_stdout":
			return "writeText(os.Stdout," + list + ")"
		case "std/io.write_stderr":
			return "writeText(os.Stderr," + list + ")"
		case "std/fs.read_lines":
			return "readLines(" + list + ")"
		case "std/fs.write_lines":
			return "writeLines(" + list + ")"
		case "read_file", "write_file", "args":
			return s.Text + "(" + list + ")"
		default:
			return fmt.Sprintf("c.apply(%q,[]any{%s})", s.Text, list)
		}
	}
	panic("invalid IR operation: " + s.Op)
}

func emitBlock(b *bytes.Buffer, block ir.Block, sig *ir.Signature, pages []ir.Page) {
	nested := func(body ir.Block) { emitBlock(b, body, sig, pages) }
	for _, s := range block {
		args := make([]string, len(s.Args))
		for i, e := range s.Args {
			args[i] = expr(e)
		}
		switch s.Op {
		case "exit":
			fmt.Fprintf(b, "panic(exitCode(%s))\n", args[0])
		case "print":
			fmt.Fprintf(b, "c.print(%s)\n", strings.Join(args, ","))
		case "loop":
			fmt.Fprintf(b, "{next:=c.iterator(%s)\n for { item,more:=next(); if !more{break}; var v%d any=item; _=v%d\n", args[0], s.Slot, s.Slot)
			nested(s.Body)
			b.WriteString("} }\n")
		case "spawn":
			b.WriteString("c.spawn(func(c *request){\n")
			nested(s.Body)
			b.WriteString("})\n")
		case "send":
			fmt.Fprintf(b, "c.send(%s,Snapshot(%s))\n", args[0], args[1])
		case "close":
			fmt.Fprintf(b, "closeChannel(%s)\n", args[0])
		case "return":
			result := args[0]
			if sig != nil {
				result = fmt.Sprintf("checkedResult(%s,%q,%q)", result, sig.OK, sig.Err)
			}
			fmt.Fprintf(b, "return %s\n", result)
		case "respond", "render":
			body := args[0]
			if s.Op == "render" {
				page := pages[s.Page-1]
				if len(page.Fields) == 0 {
					body = fmt.Sprintf("htmlBody(%q)", page.Pattern)
				} else {
					body = fmt.Sprintf("c.render(page%d,%s)", s.Page, body)
				}
			}
			fmt.Fprintf(b, "c.respond(%d,%s)\nreturn\n", s.Status, body)
		case "if":
			fmt.Fprintf(b, "if condition(%s){\n", args[0])
			nested(s.Body)
			if len(s.Else) > 0 {
				b.WriteString("} else {\n")
				nested(s.Else)
			}
			b.WriteString("}\n")
		case "match":
			fmt.Fprintf(b, "if matched:=match(%s);matched.success{\nvar v%d any=matched.value\n_=v%d\n", args[0], s.Slot, s.Slot)
			nested(s.Body)
			fmt.Fprintf(b, "} else {\nvar v%d any=matched.value\n_=v%d\n", s.Alt, s.Alt)
			nested(s.Else)
			b.WriteString("}\n")
		case "append":
			fmt.Fprintf(b, "v%d=c.setIndex(v%d,AppendIndex{},%s)\n", s.Slot, s.Slot, args[0])
		case "store":
			fmt.Fprintf(b, "v%d=c.setIndex(v%d,%s,%s)\n", s.Slot, s.Slot, args[0], args[1])
		case "let", "var":
			fmt.Fprintf(b, "var v%d any=Snapshot(%s)\n_=v%d\n", s.Slot, args[0], s.Slot)
		case "set":
			fmt.Fprintf(b, "v%d=assign(v%d,Snapshot(%s))\n", s.Slot, s.Slot, args[0])
		default:
			panic("invalid IR statement: " + s.Op)
		}
	}
}

func emitRuntime(b *bytes.Buffer, app *ir.Program) {
	pages := app.Pages
	hasTemplates := false
	for _, page := range pages {
		if len(page.Fields) > 0 {
			hasTemplates = true
			break
		}
	}
	if hasTemplates {
		b.WriteString("import \"html/template\"\n")
	}
	var helpers string
	if app.Port == 0 {
		for _, m := range app.Modules {
			if m.Path == "std/data" || m.Path == "std/fs" {
				imports, body, _ := strings.Cut(toolsSource, "// BEGIN TOOL FUNCTIONS")
				b.WriteString(strings.TrimPrefix(imports, "package main"))
				helpers = body
				break
			}
		}
	}
	b.WriteString(strings.TrimPrefix(runtimeSource, "package main"))
	b.WriteString(helpers)
	if hasTemplates {
		for i, page := range pages {
			if len(page.Fields) == 0 {
				continue
			}
			fmt.Fprintf(b, "var page%d = viewTemplate{template.Must(template.New(\"page\").Option(\"missingkey=error\").Parse(%q)), []PageField{", i+1, page.Pattern)
			for _, field := range page.Fields {
				fmt.Fprintf(b, "{Name:%q,Boolean:%t,Weight:%d},", field.Name, field.Boolean, field.Weight)
			}
			b.WriteString("}}\n")
		}
		_, render, _ := strings.Cut(renderSource, "// BEGIN RENDER")
		b.WriteString(render)
	}
	b.WriteString(value.Source())
	for _, m := range app.Modules {
		for _, typ := range m.Records {
			name := symbolName(m.ID, typ.Name)
			// Both constructor forms reach the same check after their arguments
			// have been evaluated once in source order.
			fmt.Fprintf(b, "func(c *request) record_%s(fields map[string]any) Record {\n", name)
			for _, field := range typ.Fields {
				if field.Kind != "" {
					fmt.Fprintf(b, "if !MatchesType(fields[%q],%q) {panic(failure(500))}\n", field.Name, field.Kind)
				}
				switch field.Kind {
				case "", "int", "string", "bool":
					fmt.Fprintf(b, "fields[%q]=c.item(fields[%q],true)\n", field.Name, field.Name)
				}
			}
			fmt.Fprintf(b, "return Record{%q,fields}\n}\n", typ.Identity)
		}
	}
	for _, s := range app.Globals {
		if s.Op == "let" || s.Op == "var" {
			fmt.Fprintf(b, "var v%d any\n", s.Slot)
		}
	}
	if len(app.Globals) > 0 {
		b.WriteString("func initialize(){\nc:=new(request)\n_=c\n")
		for _, s := range app.Globals {
			fmt.Fprintf(b, "v%d=Snapshot(%s)\n", s.Slot, expr(s.Args[0]))
		}
		b.WriteString("}\n")
	}
	for _, m := range app.Modules {
		for _, fn := range m.Functions {
			fmt.Fprintf(b, "func(c *request) fn_%s(", symbolName(m.ID, fn.Name))
			for _, p := range fn.Params {
				fmt.Fprintf(b, "v%d any,", p)
			}
			b.WriteString(")any{\nc.enter()\ndefer c.leave()\n")
			emitBlock(b, fn.Body, fn.Result, pages)
			b.WriteString("}\n")
		}
	}
}

func emitHandler(b *bytes.Buffer, r ir.Route, pages []ir.Page) {
	fmt.Fprintf(b, `mux.HandleFunc(%q,func(w http.ResponseWriter,r *http.Request){
 c:=&request{w:w,r:r}
 defer c.handleFailure()
`, r.Pattern)
	if r.Concurrent {
		b.WriteString("c.start()\ndefer c.stop()\n")
	}
	if r.Request != 0 {
		fmt.Fprintf(b, "var v%d any=c\n_ = v%d\n", r.Request, r.Request)
	}
	emitBlock(b, r.Body, nil, pages)
	b.WriteString("})\n")
}
