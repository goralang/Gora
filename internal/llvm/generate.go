// Package llvm lowers verified Gora IR directly to textual LLVM IR.
package llvm

import (
	_ "embed"
	"encoding/base64"
	"fmt"
	"runtime"
	"strconv"
	"strings"

	"github.com/goralang/Gora/internal/diag"
	"github.com/goralang/Gora/internal/ir"
)

//go:embed runtime.ll
var support string

//go:embed values.ll
var values string

//go:embed posix.ll
var posix string

//go:embed darwin.ll
var darwin string

//go:embed windows.ll
var windows string

func unsupported(at int, feature string) error {
	return &diag.Error{Code: "E089", Offset: at, Arg: feature}
}

// Check is independent of Clang. Check unused functions and both arms too.
func Check(p *ir.Program) error {
	return p.Walk(func(s ir.Step) error {
		switch s.Op {
		case "chan", "receive", "none", "int", "bool", "string", "load", "binary", "array", "index", "slice", "call",
			"record", "object", "field", "ok", "err", "typed_err":
			return nil
		case "intrinsic":
			switch s.Text {
			case "args", "read_file", "write_file", "std/io.write_stdout", "std/io.write_stderr",
				"std/fs.read_lines", "std/fs.write_lines", "std/fs.read_local", "std/fs.read_tree",
				"std/data.decode_string", "std/data.encode", "std/data.render_html", "len", "byte_len", "push", "join", "split", "trim", "replace", "contains", "starts_with", "ends_with",
				"lower", "upper", "is_alpha", "is_digit", "std/text.rune_count", "std/text.byte_slice",
				"std/dict.new", "std/dict.has", "std/dict.keys", "std/data.kind":
				return nil
			}
			return unsupported(s.At, s.Text)
		default:
			return unsupported(s.At, s.Op)
		}
	}, func(s ir.Stmt) error {
		switch s.Op {
		case "spawn", "send", "close", "respond", "render", "let", "var", "set", "loop", "if", "match", "append", "store", "print", "exit", "return":
			return nil
		default:
			return unsupported(s.At, s.Op)
		}
	})
}

// Symbols use only module numbers and Gora identifiers. User functions
// are internal to this translation unit, so %V needs no platform C ABI.
func symbol(id int, name string) string { return fmt.Sprintf("@fn%d_%s", id, name) }

type module struct {
	data      strings.Builder
	callbacks strings.Builder
	tasks     int
	pages     []ir.Page
	records   map[int]map[string]string
	literals  map[string]string
}

// Constants are length-delimited for string values. The trailing zero is
// used only by compiler-generated field names and nominal type identities.
func (m *module) literal(s string) string {
	if name, ok := m.literals[s]; ok {
		return name
	}
	name := "@lit." + strconv.Itoa(len(m.literals))
	m.literals[s] = name
	fmt.Fprintf(&m.data, "%s = private constant [%d x i8] c\"", name, len(s)+1)
	for i := 0; i < len(s); i++ {
		c := s[i]
		if c < 32 || c == 127 || c == '"' || c == '\\' {
			const hex = "0123456789ABCDEF"
			m.data.WriteByte('\\')
			m.data.WriteByte(hex[c>>4])
			m.data.WriteByte(hex[c&15])
		} else {
			m.data.WriteByte(c)
		}
	}
	m.data.WriteString("\\00\"\n")
	return name
}

func intrinsic(name string) string {
	switch name {
	case "std/dict.new":
		return "dict_new"
	case "std/dict.has":
		return "dict_has"
	case "std/dict.keys":
		return "dict_keys"
	case "std/data.kind":
		return "data_kind"
	}
	return strings.ReplaceAll(strings.TrimPrefix(strings.TrimPrefix(name, "std/text."), "std/"), ".", "_")
}

func operands(a []string) string {
	args := make([]string, len(a))
	for i, x := range a {
		args[i] = "%V " + x
	}
	return strings.Join(args, ", ")
}

type function struct {
	*module
	signature            *ir.Signature
	entry, body, cleanup strings.Builder
	globals              map[ir.Slot]string
	seq                  int
	locals               []string
}

func (f *function) fresh() string {
	f.seq++
	return "r" + strconv.Itoa(f.seq)
}
func (f *function) line(format string, args ...any) {
	fmt.Fprintf(&f.body, "  "+format+"\n", args...)
}
func (f *function) label(name string) { f.body.WriteString(name + ":\n") }
func (f *function) result(format string, args ...any) string {
	reg := "%" + f.fresh()
	f.body.WriteString("  " + reg + " = ")
	fmt.Fprintf(&f.body, format+"\n", args...)
	return reg
}
func (f *function) slot(n ir.Slot) string {
	if global := f.globals[n]; global != "" {
		return global
	}
	return "%v" + strconv.Itoa(int(n))
}

// Allocate once per invocation, never once per loop iteration. A common
// epilogue releases all slots, including iterators on early returns.
func (f *function) alloc(name, init string) {
	if strings.HasPrefix(name, "%v") {
		f.locals = append(f.locals, name)
	}
	fmt.Fprintf(&f.entry, "  %s = alloca %%V\n  store %%V %s, ptr %s\n", name, init, name)
	fmt.Fprintf(&f.cleanup, "  call void @put(ptr %s, %%V zeroinitializer, i64 0)\n", name)
}

func (f *function) operation(s ir.Step, a []string) string {
	switch s.Op {
	case "chan":
		return f.result("call %%V @channel()")
	case "receive":
		return f.result("call %%V @receive(%s)", operands(a))
	case "none":
		return "zeroinitializer"
	case "int":
		return "{ i64 1, i64 " + s.Text + " }"
	case "bool":
		if s.Text == "true" {
			return "{ i64 2, i64 1 }"
		}
		return "{ i64 2, i64 0 }"
	case "load":
		return f.result("call %%V @read_slot(ptr %s)", f.slot(s.Slot))
	case "binary":
		return f.binary(s.Text, a[0], a[1])
	case "array":
		v := f.result("call %%V @array(i64 %d)", len(a))
		for i, x := range a {
			f.line("call void @fill(%%V %s, i64 %d, %%V %s)", v, i, x)
		}
		return v
	case "string":
		return f.result("call %%V @literal(ptr %s, i64 %d)", f.literal(s.Text), len(s.Text))
	case "index":
		return f.result("call %%V @index_value(%s)", operands(a))
	case "slice":
		lo, hi := ir.Bounds(s, a, "zeroinitializer")
		mask := map[string]int{"lo": 1, "hi": 2, "both": 3}[s.Text]
		return f.result("call %%V @slice(%%V %s, %%V %s, %%V %s, i64 %d)", a[0], lo, hi, mask)
	case "intrinsic":
		return f.result("call %%V @%s(%s)", intrinsic(s.Text), operands(a))
	case "call":
		return f.result("call %%V %s(%s)", symbol(s.Module, s.Text), operands(a))
	case "record", "object":
		identity := ""
		if s.Op == "record" {
			identity = f.records[s.Module][s.Text]
		}
		out := f.result("call %%V @object(ptr %s)", f.literal(identity))
		for i, field := range s.Fields {
			f.line("call void @init_field(%%V %s, ptr %s, ptr %s, %%V %s)", out, f.literal(field.Name), f.literal(field.Kind), a[i])
		}
		return out
	case "field":
		return f.result("call %%V @field(%%V %s, ptr %s)", a[0], f.literal(s.Text))
	case "ok", "typed_err":
		return f.result("call %%V @result(%%V %s, i64 %d)", a[0], flag(s.Op == "ok"))
	case "err":
		return f.result("call %%V @error_text(%%V %s)", a[0])
	}
	panic("unverified LLVM operation: " + s.Op)
}

func flag(b bool) int {
	if b {
		return 1
	}
	return 0
}

var arithmetic = map[string]string{"-": "ssub", "*": "smul"}
var comparison = map[string]string{"<": "slt", "<=": "sle", ">": "sgt", ">=": "sge"}

func (f *function) binary(op, x, y string) string {
	if op == "+" {
		return f.result("call %%V @plus(%%V %s, %%V %s)", x, y)
	}
	if op == "==" || op == "!=" {
		return f.result("call %%V @equal(%%V %s, %%V %s, i64 %d)", x, y, flag(op == "!="))
	}
	a := f.result("call i64 @as(%%V %s, i64 1)", x)
	b := f.result("call i64 @as(%%V %s, i64 1)", y)
	if name := arithmetic[op]; name != "" {
		pair := f.result("call {i64,i1} @llvm.%s.with.overflow.i64(i64 %s, i64 %s)", name, a, b)
		return f.result("call %%V @checked({i64,i1} %s)", pair)
	}
	if op == "/" || op == "%" {
		return f.result("call %%V @divide(i64 %s, i64 %s, i1 %t)", a, b, op == "%")
	}
	test := f.result("icmp %s i64 %s, %s", comparison[op], a, b)
	return f.result("call %%V @boolean(i1 %s)", test)
}

// block returns true when there is no fallthrough edge.
func (f *function) block(body ir.Block) bool {
	for _, s := range body {
		args := make([]string, len(s.Args))
		for i, e := range s.Args {
			args[i] = ir.Fold(e, f.operation)
		}
		switch s.Op {
		case "let", "var", "set":
			slot := f.slot(s.Slot)
			if s.Op != "set" {
				f.alloc(slot, "zeroinitializer")
			}
			f.line("call void @put(ptr %s, %%V %s, i64 %d)", slot, args[0], flag(s.Op == "set"))
		case "spawn":
			f.spawn(s.Body)
		case "send":
			f.line("call void @channel_send(%s)", operands(args))
		case "close":
			f.line("call void @channel_close(%s)", operands(args))
		case "respond", "render":
			if s.Op == "render" {
				pattern := f.pages[s.Page-1].Pattern
				f.line("call void @view(i64 %d, ptr %s, i64 %d, %%V %s)", s.Status, f.literal(pattern), len(pattern), args[0])
			} else {
				f.line("call void @answer(i64 %d, %%V %s)", s.Status, args[0])
			}
			f.line("br label %%done")
			return true
		case "store":
			f.line("call void @store_item(ptr %s, %s)", f.slot(s.Slot), operands(args))
		case "append":
			f.line("call void @append(ptr %s, %%V %s)", f.slot(s.Slot), args[0])
		case "return":
			if sig := f.signature; sig != nil {
				args[0] = f.result("call %%V @checked_result(%%V %s, ptr %s, ptr %s)", args[0], f.literal(sig.OK), f.literal(sig.Err))
			}
			f.line("store %%V %s, ptr %%retval", args[0])
			f.line("br label %%done")
			return true
		case "exit":
			f.line("call void @quit(%%V %s)", args[0])
			f.line("unreachable")
			return true
		case "print":
			for _, v := range args {
				f.line("call void @print(%%V %s)", v)
			}
			f.line("call void @newline()")
		case "if", "match":
			var test string
			if s.Op == "match" {
				n := f.result("call i64 @success(%%V %s)", args[0])
				test = f.result("icmp ne i64 %s, 0", n)
			} else {
				test = f.result("call i1 @truth(%%V %s)", args[0])
			}
			bind := func(slot ir.Slot) {
				if s.Op == "match" {
					f.alloc(f.slot(slot), "zeroinitializer")
					v := f.result("call %%V @payload(%%V %s)", args[0])
					f.line("call void @put(ptr %s, %%V %s, i64 0)", f.slot(slot), v)
				}
			}
			id := f.fresh()
			f.line("br i1 %s, label %%yes%s, label %%no%s", test, id, id)
			f.label("yes" + id)
			bind(s.Slot)
			yes := f.block(s.Body)
			if !yes {
				f.line("br label %%join%s", id)
			}
			f.label("no" + id)
			bind(s.Alt)
			no := f.block(s.Else)
			if !no {
				f.line("br label %%join%s", id)
			}
			if yes && no {
				return true
			}
			f.label("join" + id)
		case "loop":
			f.loop(s, args[0])
		default:
			panic("unverified LLVM statement: " + s.Op)
		}
	}
	return false
}

func (f *function) loop(s ir.Stmt, a string) {
	id := f.fresh()
	hold := "%hold" + id
	slot := f.slot(s.Slot)
	f.alloc(hold, "zeroinitializer")
	f.alloc(slot, "zeroinitializer")
	f.line("call void @put(ptr %s, %%V %s, i64 0)", hold, a)
	n := f.result("call i64 @size(%%V %s)", a)
	f.line("br label %%start%s", id)
	f.label("start" + id)
	f.line("br label %%test%s", id)
	f.label("test" + id)
	i := f.result("phi i64 [0, %%start%s], [%%inc%s, %%next%s]", id, id, id)
	ready := f.result("call i64 @more(%%V %s, i64 %s, i64 %s)", a, i, n)
	more := f.result("icmp ne i64 %s, 0", ready)
	f.line("br i1 %s, label %%body%s, label %%end%s", more, id, id)
	f.label("body" + id)
	item := f.result("call %%V @item(%%V %s, i64 %s)", a, i)
	f.line("call void @put(ptr %s, %%V %s, i64 0)", slot, item)
	if !f.block(s.Body) {
		f.line("br label %%next%s", id)
	}
	f.label("next" + id)
	f.line("%%inc%s = call i64 @next_pos(%%V %s, i64 %s)", id, a, i)
	f.line("br label %%test%s", id)
	f.label("end" + id)
	f.line("call void @put(ptr %s, %%V zeroinitializer, i64 0)", hold)
}

// Handlers and tasks use the same no-argument callback ABI. Bindings
// travel through the active request, never a pointer to a parent stack.
func (f *function) callback(name string, body ir.Block) {
	if !f.block(body) {
		f.line("br label %%done")
	}
	fmt.Fprintf(&f.callbacks, "\ndefine internal void %s() {\nentry:\n%sdone:\n%s  ret void\n}\n", name, f.entry.String()+f.body.String(), f.cleanup.String())
}

func (f *function) spawn(body ir.Block) {
	f.tasks++
	name := "@task." + strconv.Itoa(f.tasks)
	child := function{module: f.module, globals: f.globals}
	id := f.result("call i64 @task_begin(ptr %s, i64 %d)", name, len(f.locals))
	for i, slot := range f.locals {
		v := f.result("call %%V @read_slot(ptr %s)", slot)
		f.line("call void @task_save(i64 %s, i64 %d, %%V %s)", id, i, v)
		child.alloc(slot, "zeroinitializer")
		arg := child.result("call %%V @task_take(i64 %d)", i)
		child.line("store %%V %s, ptr %s", arg, slot)
	}
	child.callback(name, body)
	f.line("call void @task_start(i64 %s)", id)
}

func (f *function) server(p *ir.Program) {
	f.pages = p.Pages
	for _, origin := range p.Origins {
		f.line("call void @allow_origin(ptr %s)", f.literal(origin))
	}
	for i, r := range p.Routes {
		name := "@route." + strconv.Itoa(i)
		handler := function{module: f.module, globals: f.globals}
		if c := r.Constant; c != nil {
			handler.line("call void @fixed(i64 %d, ptr %s, ptr %s, i64 %d)", c.Status, f.literal(c.MIME), f.literal(c.Body), len(c.Body))
		} else if r.Request != 0 {
			slot := handler.slot(r.Request)
			handler.alloc(slot, "zeroinitializer")
			value := handler.result("call %%V @request_value()")
			handler.line("store %%V %s, ptr %s", value, slot)
		}
		handler.callback(name, r.Body)
		f.line("call void @route(ptr %s, ptr %s, i64 %d)", f.literal(r.Pattern), name, flag(r.Concurrent))
	}
	for _, m := range p.Statics {
		f.line("call void @route(ptr %s, ptr null, i64 0)", f.literal(m.Pattern))
		for _, file := range m.Files {
			f.line("call void @asset(ptr %s, ptr %s)", f.literal(file.Name), f.literal(base64.StdEncoding.EncodeToString(file.Data)))
		}
	}
	f.line("call void @serve(i64 %d)", p.Port)
}

func (f *function) emit(dst *strings.Builder, id int, fn ir.Function) {
	var params []string
	for i, p := range fn.Params {
		arg := "%p" + strconv.Itoa(i)
		params = append(params, "%V "+arg)
		f.alloc(f.slot(p), arg)
	}
	fmt.Fprintf(dst, "\ndefine internal %%V %s(%s) {\nentry:\n  call void @enter()\n  %%retval = alloca %%V\n", symbol(id, fn.Name), strings.Join(params, ", "))
	f.block(fn.Body)
	dst.WriteString(f.entry.String())
	dst.WriteString(f.body.String())
	dst.WriteString("done:\n")
	dst.WriteString(f.cleanup.String())
	dst.WriteString("  call void @leave()\n  %out = load %V, ptr %retval\n  ret %V %out\n}\n")
}

// Generate emits one standalone .ll module. The driver supplies the host
// target triple and data layout. The platform layer supplies system calls.
func Generate(p *ir.Program) ([]byte, error) {
	if err := Check(p); err != nil {
		return nil, err
	}
	var dst strings.Builder
	dst.WriteString(support)
	dst.WriteString(values)
	if runtime.GOOS == "windows" {
		dst.WriteString(windows)
	} else if runtime.GOOS == "darwin" {
		dst.WriteString(darwin)
	} else {
		dst.WriteString(posix)
	}
	globals := map[ir.Slot]string{}
	mod := &module{records: map[int]map[string]string{}, literals: map[string]string{}}
	for _, m := range p.Modules {
		mod.records[m.ID] = map[string]string{}
		for _, r := range m.Records {
			mod.records[m.ID][r.Name] = r.Identity
		}
	}
	main := function{module: mod, globals: globals}
	for _, s := range p.Globals {
		if s.Op != "set" {
			name := "@g" + strconv.Itoa(int(s.Slot))
			globals[s.Slot] = name
			fmt.Fprintf(&dst, "%s = internal global %%V zeroinitializer\n", name)
			fmt.Fprintf(&main.cleanup, "  call void @put(ptr %s, %%V zeroinitializer, i64 0)\n", name)
		}
		v := ir.Fold(s.Args[0], main.operation)
		main.line("call void @put(ptr %s, %%V %s, i64 %d)", globals[s.Slot], v, flag(s.Op == "set"))
	}
	for _, m := range p.Modules {
		for _, fn := range m.Functions {
			f := function{module: mod, signature: fn.Result, globals: globals}
			f.emit(&dst, m.ID, fn)
		}
	}
	if p.Port != 0 {
		main.server(p)
		dst.WriteString(mod.callbacks.String())
	} else {
		main.line("%%result = call %%V @fn0_main()")
		main.line("call void @drop(%%V %%result)")
	}
	dst.WriteString("\ndefine i32 @gora_main() {\n")
	dst.WriteString(main.body.String())

	dst.WriteString(main.cleanup.String())
	dst.WriteString("  call void @verify_clean()\n  ret i32 0\n}\n")
	dst.WriteString(mod.data.String())
	return []byte(dst.String()), nil
}
