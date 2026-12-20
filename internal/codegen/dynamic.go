package codegen

import (
	"bytes"
	_ "embed"
	"encoding/json"
	"fmt"
	"strconv"
	"strings"

	"github.com/goralang/Gora/internal/ast"
)

//go:embed runtime.go.tmpl
var runtimeSource string

// The prefixes keep source identifiers separate from Go keywords and helpers.
func expr(e *ast.Expr) string {
	switch {
	case e.Elements != nil:
		items := make([]string, len(e.Elements))
		for i, v := range e.Elements {
			items[i] = expr(v)
		}
		return "c.array(" + strings.Join(items, ",") + ")"
	case e.Index != nil:
		return "element(" + expr(e.Left) + "," + expr(e.Index) + ")"
	case e.Text == "<-":
		return "c.receive(" + expr(e.Right) + ")"
	case e.Args != nil:
		args := make([]string, len(e.Args))
		for i, a := range e.Args {
			args[i] = expr(a)
		}
		switch e.Text {
		case "chan":
			return "newChannel()"
		case "len":
			return "length(" + args[0] + ")"
		case "ok":
			return "result{true," + args[0] + "}"
		case "err":
			return "makeError(" + args[0] + ")"
		}
		return "c.fn_" + e.Text + "(" + strings.Join(args, ",") + ")"
	case e.Member != "":
		return fmt.Sprintf("c.field(%s,%q)", expr(e.Left), e.Member)
	case e.Fields != nil:
		var fields []string
		for _, f := range e.Fields {
			fields = append(fields, fmt.Sprintf("%q:c.item(%s)", f.Key, expr(f.Value)))
		}
		return "map[string]any{" + strings.Join(fields, ",") + "}"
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

func emitBlock(b *bytes.Buffer, block ast.Block) {
	for _, stmt := range block.Statements {
		switch {
		case stmt.Loop != nil:
			fmt.Fprintf(b, "{next:=c.iterator(%s)\n for { item,more:=next(); if !more{break}; var v_%s any=item; _=v_%s\n", expr(stmt.Value), stmt.Name, stmt.Name)
			emitBlock(b, *stmt.Loop)
			b.WriteString("} }\n")
		case stmt.Go != nil:
			b.WriteString("c.spawn(func(c *request){\n")
			emitBlock(b, *stmt.Go)
			b.WriteString("})\n")
		case stmt.Send != nil:
			fmt.Fprintf(b, "c.send(%s,%s)\n", expr(stmt.Send), expr(stmt.Value))
		case stmt.Close != nil:
			fmt.Fprintf(b, "closeChannel(%s)\n", expr(stmt.Close))
		case stmt.Return != nil:
			r := stmt.Return
			if r.Status == 0 {
				fmt.Fprintf(b, "return %s\n", expr(r.Value))
			} else {
				fmt.Fprintf(b, "c.respond(%d,%s)\nreturn\n", r.Status, expr(r.Value))
			}
		case stmt.Branch != nil:
			br := stmt.Branch
			fmt.Fprintf(b, "if condition(%s){\n", expr(br.Condition))
			emitBlock(b, br.Then)
			if len(br.Else.Statements) > 0 {
				b.WriteString("} else {\n")
				emitBlock(b, br.Else)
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
				emitBlock(b, arm.Body)
			}
			b.WriteString("}\n")
		case stmt.Declare:
			fmt.Fprintf(b, "var v_%s any=%s\n_ = v_%s\n", stmt.Name, expr(stmt.Value), stmt.Name)
		default:
			fmt.Fprintf(b, "v_%s=assign(v_%s,%s)\n", stmt.Name, stmt.Name, expr(stmt.Value))
		}
	}
}

func emitRuntime(b *bytes.Buffer, app *ast.App) {
	b.WriteString(runtimeSource)
	for _, s := range app.Globals {
		if s.Declare {
			fmt.Fprintf(b, "var v_%s any\n", s.Name)
		}
	}
	if len(app.Globals) > 0 {
		b.WriteString("func init(){\nc:=new(request)\n_ = c\n")
		for _, s := range app.Globals {
			fmt.Fprintf(b, "v_%s=%s\n", s.Name, expr(s.Value))
		}
		b.WriteString("}\n")
	}
	for _, fn := range app.Functions {
		fmt.Fprintf(b, "func(c *request) fn_%s(", fn.Name)
		for _, name := range fn.Params {
			fmt.Fprintf(b, "v_%s any,", name)
		}
		b.WriteString(")any{\nc.enter()\ndefer c.leave()\n")
		emitBlock(b, fn.Body)
		b.WriteString("}\n")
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
	emitBlock(b, r.Body)
	b.WriteString("})\n")
}
