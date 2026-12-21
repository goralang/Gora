package codegen

import (
	"bytes"
	_ "embed"
	"encoding/json"
	"fmt"
	"strconv"
	"strings"

	"github.com/goralang/Gora/internal/ast"
	"github.com/goralang/Gora/internal/sema"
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

// The prefixes keep source identifiers separate from Go keywords and helpers.
func expr(e *ast.Expr) string {
	if e == nil {
		return "nil"
	}
	switch {
	case e.Elements != nil:
		items := make([]string, len(e.Elements))
		for i, v := range e.Elements {
			items[i] = expr(v)
		}
		return "c.array(" + strings.Join(items, ",") + ")"
	case e.Index != nil || e.Slice:
		return fmt.Sprintf("c.access(%s,%s,%s,%t)", expr(e.Left), expr(e.Index), expr(e.End), e.Slice)
	case e.Text == "<-":
		return "c.receive(" + expr(e.Right) + ")"
	case e.Args != nil:
		args := make([]string, len(e.Args))
		for i, a := range e.Args {
			args[i] = expr(a)
		}
		if e.Builtin != "" {
			if fn := tools[e.Builtin]; fn != "" {
				return fn + "(" + strings.Join(args, ",") + ")"
			}
			switch e.Builtin {
			case "std/io.write_stdout":
				return "writeText(os.Stdout," + args[0] + ")"
			case "std/io.write_stderr":
				return "writeText(os.Stderr," + args[0] + ")"
			case "std/fs.read_lines":
				return "readLines(" + args[0] + ")"
			case "std/fs.write_lines":
				return "writeLines(" + args[0] + "," + args[1] + ")"
			case "read_file", "write_file", "args":
				return e.Builtin + "(" + strings.Join(args, ",") + ")"
			default:
				return fmt.Sprintf("c.apply(%q,[]any{%s})", e.Builtin, strings.Join(args, ","))
			}
		}
		switch e.Text {
		case "chan":
			return "newChannel()"
		case "ok":
			return "result{true,Snapshot(" + args[0] + ")}"
		case "err":
			return "makeError(" + args[0] + ")"
		}
		return "c.fn_" + symbolName(e.Target, e.Text) + "(" + strings.Join(args, ",") + ")"
	case e.Member != "":
		return fmt.Sprintf("c.field(%s,%q)", expr(e.Left), e.Member)
	case e.Fields != nil:
		var fields []string
		for _, f := range e.Fields {
			v := expr(f.Value)
			if e.Text == "{" {
				v = "c.item(" + v + ",false)"
			}
			fields = append(fields, fmt.Sprintf("%q:%s", f.Key, v))
		}
		object := "map[string]any{" + strings.Join(fields, ",") + "}"
		if e.Text != "{" {
			return fmt.Sprintf("c.record_%s(%s)", symbolName(e.Target, e.Text), object)
		}
		return object
	case e.Text == "none":
		return "None{}"
	case e.Right != nil:
		left := "int64(0)"
		if e.Left != nil {
			left = expr(e.Left)
		} else if e.Right.Text == "9223372036854775808" {
			return "int64(-9223372036854775808)"
		}
		return fmt.Sprintf("c.binary(%q,%s,%s)", e.Text, left, expr(e.Right))
	case e.Text[0] == '"':
		var str string
		// String literals are validated as JSON by the lexer.
		_ = json.Unmarshal([]byte(e.Text), &str)
		return strconv.Quote(str)
	case e.Text[0] >= '0' && e.Text[0] <= '9':
		return "int64(" + e.Text + ")"
	case e.Text == "true" || e.Text == "false":
		return e.Text
	default:
		return "v_" + e.Text
	}
}

func returnExpr(e *ast.Expr, sig *ast.ResultType) string {
	if sig == nil {
		return expr(e)
	}
	var v string
	if e.Text == "err" && e.Args != nil {
		v = "result{false," + expr(e.Args[0]) + "}"
	} else {
		v = expr(e)
	}
	return fmt.Sprintf("checkedResult(%s,%q,%q)", v, sig.OK, sig.Err)
}

func emitBlock(b *bytes.Buffer, block ast.Block, sig *ast.ResultType) {
	for _, stmt := range block.Statements {
		switch {
		case stmt.Effect != nil:
			if stmt.Effect.Text == "exit" {
				fmt.Fprintf(b, "panic(exitCode(%s))\n", expr(stmt.Effect.Args[0]))
			} else {
				args := []string{}
				for _, arg := range stmt.Effect.Args {
					args = append(args, expr(arg))
				}
				fmt.Fprintf(b, "c.print(%s)\n", strings.Join(args, ","))
			}
		case stmt.Loop != nil:
			fmt.Fprintf(b, "{next:=c.iterator(%s)\n for { item,more:=next(); if !more{break}; var v_%s any=item; _=v_%s\n", expr(stmt.Value), stmt.Name, stmt.Name)
			emitBlock(b, *stmt.Loop, sig)
			b.WriteString("} }\n")
		case stmt.Go != nil:
			b.WriteString("c.spawn(func(c *request){\n")
			emitBlock(b, *stmt.Go, sig)
			b.WriteString("})\n")
		case stmt.Send != nil:
			fmt.Fprintf(b, "c.send(%s,Snapshot(%s))\n", expr(stmt.Send), expr(stmt.Value))
		case stmt.Close != nil:
			fmt.Fprintf(b, "closeChannel(%s)\n", expr(stmt.Close))
		case stmt.Return != nil:
			r := stmt.Return
			if r.Status == 0 {
				fmt.Fprintf(b, "return %s\n", returnExpr(r.Value, sig))
			} else {
				body := expr(r.Value)
				if r.HTML != nil {
					if len(r.Value.Fields) == 0 {
						body = "htmlBody(" + expr(r.HTML) + ")"
					} else {
						body = fmt.Sprintf("c.render(page%d,%s)", r.HTML.Offset, body)
					}
				}
				fmt.Fprintf(b, "c.respond(%d,%s)\nreturn\n", r.Status, body)
			}
		case stmt.Branch != nil:
			br := stmt.Branch
			fmt.Fprintf(b, "if condition(%s){\n", expr(br.Condition))
			emitBlock(b, br.Then, sig)
			if len(br.Else.Statements) > 0 {
				b.WriteString("} else {\n")
				emitBlock(b, br.Else, sig)
			}
			b.WriteString("}\n")
		case stmt.Match != nil:
			m := stmt.Match
			cond := "matched.success"
			if !m.Arms[0].Success {
				cond = "!matched.success"
			}
			fmt.Fprintf(b, "if matched:=match(%s);%s{\n", expr(m.Value), cond)
			for i, arm := range m.Arms {
				if i != 0 {
					b.WriteString("} else {\n")
				}
				fmt.Fprintf(b, "var v_%s any=matched.value\n_ = v_%s\n", arm.Name, arm.Name)
				emitBlock(b, arm.Body, sig)
			}
			b.WriteString("}\n")
		case stmt.Append:
			fmt.Fprintf(b, "v_%s=c.setIndex(v_%s,AppendIndex{},%s)\n", stmt.Name, stmt.Name, expr(stmt.Value))
		case stmt.Index != nil:
			fmt.Fprintf(b, "v_%s=c.setIndex(v_%s,%s,%s)\n", stmt.Name, stmt.Name, expr(stmt.Index), expr(stmt.Value))
		case stmt.Declare:
			fmt.Fprintf(b, "var v_%s any=Snapshot(%s)\n_ = v_%s\n", stmt.Name, expr(stmt.Value), stmt.Name)
		default:
			fmt.Fprintf(b, "v_%s=assign(v_%s,Snapshot(%s))\n", stmt.Name, stmt.Name, expr(stmt.Value))
		}
	}
}

func emitRuntime(b *bytes.Buffer, app *ast.App, pages []sema.RuntimePage) {
	if len(pages) > 0 {
		b.WriteString("import \"html/template\"\n")
	}
	var helpers string
	if app.Port == nil {
		for _, m := range app.Libraries {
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
	if len(pages) > 0 {
		for _, page := range pages {
			fmt.Fprintf(b, "var page%d = viewTemplate{template.Must(template.New(\"page\").Option(\"missingkey=error\").Parse(%q)), []PageField{", page.Literal.Offset, page.Pattern)
			for _, field := range page.Fields {
				fmt.Fprintf(b, "{Name:%q,Boolean:%t,Weight:%d},", field.Name, field.Boolean, field.Weight)
			}
			b.WriteString("}}\n")
		}
		_, render, _ := strings.Cut(renderSource, "// BEGIN RENDER")
		b.WriteString(render)
	}
	b.WriteString(value.Source())
	for _, m := range app.Modules() {
		for _, typ := range m.Types {
			name := symbolName(m.ID, typ.Name)
			// Both constructor forms reach the same check after their arguments
			// have been evaluated once in source order.
			fmt.Fprintf(b, "func(c *request) record_%s(fields map[string]any) Record {\n", name)
			for _, field := range typ.Fields {
				if field.Resolved != "" {
					fmt.Fprintf(b, "if !MatchesType(fields[%q],%q) {panic(failure(500))}\n", field.Name, field.Resolved)
				}
				switch field.Resolved {
				case "", "int", "string", "bool":
					fmt.Fprintf(b, "fields[%q]=c.item(fields[%q],true)\n", field.Name, field.Name)
				}
			}
			fmt.Fprintf(b, "return Record{%q,fields}\n}\n", m.TypeName(typ.Name))
			fmt.Fprintf(b, "func(c *request) fn_%s(", name)
			for _, field := range typ.Fields {
				fmt.Fprintf(b, "v_%s any,", field.Name)
			}
			fmt.Fprintf(b, ")any{return c.record_%s(map[string]any{", name)
			for _, field := range typ.Fields {
				fmt.Fprintf(b, "%q:v_%s,", field.Name, field.Name)
			}
			b.WriteString("})}\n")
		}
	}
	for _, s := range app.Globals {
		if s.Declare {
			fmt.Fprintf(b, "var v_%s any\n", s.Name)
		}
	}
	if len(app.Globals) > 0 {
		b.WriteString("func initialize(){\nc:=new(request)\n_ = c\n")
		for _, s := range app.Globals {
			fmt.Fprintf(b, "v_%s=Snapshot(%s)\n", s.Name, expr(s.Value))
		}
		b.WriteString("}\n")
	}
	for _, m := range app.Modules() {
		for _, fn := range m.Functions {
			fmt.Fprintf(b, "func(c *request) fn_%s(", symbolName(m.ID, fn.Name))
			for _, name := range fn.Params {
				fmt.Fprintf(b, "v_%s any,", name)
			}
			b.WriteString(")any{\nc.enter()\ndefer c.leave()\n")
			emitBlock(b, fn.Body, fn.Signature)
			if fn.Name == "main" && app.MainFallsThrough {
				b.WriteString("return None{}\n")
			}
			b.WriteString("}\n")
		}
	}
}

func emitHandler(b *bytes.Buffer, r ast.Route) {
	fmt.Fprintf(b, `mux.HandleFunc(%q,func(w http.ResponseWriter,r *http.Request){
 c:=&request{w:w,r:r}
 defer c.handleFailure()
`, r.Pattern)
	if r.Concurrent {
		b.WriteString("c.start()\ndefer c.stop()\n")
	}
	if r.Request != "" {
		fmt.Fprintf(b, "var v_%s any=c\n_ = v_%s\n", r.Request, r.Request)
	}
	emitBlock(b, r.Body, nil)
	b.WriteString("})\n")
}
