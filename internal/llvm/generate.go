// Package llvm lowers verified Gora IR directly to textual LLVM IR.
package llvm

import (
	_ "embed"
	"fmt"
	"runtime"
	"strconv"
	"strings"

	"github.com/goralang/Gora/internal/diag"
	"github.com/goralang/Gora/internal/ir"
)

//go:embed runtime.ll
var support string

//go:embed posix.ll
var posix string

//go:embed windows.ll
var windows string

func unsupported(at int, feature string) error {
	return &diag.Error{Code: "E089", Offset: at, Arg: feature}
}

// Check is independent of Clang. Check unused functions and both arms too.
func Check(p *ir.Program) error {
	if p.Port != 0 {
		return unsupported(p.PortAt, "HTTP")
	}
	for _, m := range p.Modules {
		for _, f := range m.Functions {
			if f.Result != nil {
				return unsupported(f.At, "result")
			}
		}
	}
	return p.Walk(func(s ir.Step) error {
		switch s.Op {
		case "none", "int", "bool", "load", "binary", "array", "index", "call":
			return nil
		case "intrinsic":
			if s.Text == "len" {
				return nil
			}
			return unsupported(s.At, s.Text)
		default:
			return unsupported(s.At, s.Op)
		}
	}, func(s ir.Stmt) error {
		switch s.Op {
		case "let", "var", "set", "loop", "if", "print", "exit", "return":
			return nil
		default:
			return unsupported(s.At, s.Op)
		}
	})
}

// Symbols use only module numbers and Gora identifiers. User functions
// are internal to this translation unit, so %V needs no platform C ABI.
func symbol(id int, name string) string { return fmt.Sprintf("@fn%d_%s", id, name) }

type function struct {
	entry, body, cleanup strings.Builder
	globals              map[ir.Slot]string
	seq                  int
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
	fmt.Fprintf(&f.entry, "  %s = alloca %%V\n  store %%V %s, ptr %s\n", name, init, name)
	fmt.Fprintf(&f.cleanup, "  call void @put(ptr %s, %%V zeroinitializer, i1 false)\n", name)
}

func (f *function) operation(s ir.Step, a []string) string {
	switch s.Op {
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
	case "index":
		return f.result("call %%V @index(%%V %s, %%V %s)", a[0], a[1])
	case "intrinsic":
		return f.result("call %%V @len(%%V %s)", a[0])
	case "call":
		args := make([]string, len(a))
		for i, x := range a {
			args[i] = "%V " + x
		}
		return f.result("call %%V %s(%s)", symbol(s.Module, s.Text), strings.Join(args, ", "))
	}
	panic("unverified LLVM operation: " + s.Op)
}

var arithmetic = map[string]string{"+": "sadd", "-": "ssub", "*": "smul"}
var comparison = map[string]string{"<": "slt", "<=": "sle", ">": "sgt", ">=": "sge"}

func (f *function) binary(op, x, y string) string {
	if op == "==" || op == "!=" {
		return f.result("call %%V @equal(%%V %s, %%V %s, i1 %t)", x, y, op == "!=")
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
			f.line("call void @put(ptr %s, %%V %s, i1 %t)", slot, args[0], s.Op == "set")
		case "return":
			f.line("store %%V %s, ptr %%retval", args[0])
			f.line("br label %%done")
			return true
		case "exit":
			f.line("call void @quit(%%V %s)", args[0])
			f.line("unreachable")
			return true
		case "print":
			for i, v := range args {
				if i > 0 {
					f.line("call void @char(i8 32)")
				}
				f.line("call void @print(%%V %s)", v)
			}
			f.line("call void @char(i8 10)")
		case "if":
			test := f.result("call i1 @truth(%%V %s)", args[0])
			id := f.fresh()
			f.line("br i1 %s, label %%yes%s, label %%no%s", test, id, id)
			f.label("yes" + id)
			yes := f.block(s.Body)
			if !yes {
				f.line("br label %%join%s", id)
			}
			f.label("no" + id)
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
	f.line("call void @put(ptr %s, %%V %s, i1 false)", hold, a)
	n := f.result("call i64 @size(%%V %s)", a)
	f.line("br label %%start%s", id)
	f.label("start" + id)
	f.line("br label %%test%s", id)
	f.label("test" + id)
	i := f.result("phi i64 [0, %%start%s], [%%inc%s, %%next%s]", id, id, id)
	more := f.result("icmp ult i64 %s, %s", i, n)
	f.line("br i1 %s, label %%body%s, label %%end%s", more, id, id)
	f.label("body" + id)
	item := f.result("call %%V @item(%%V %s, i64 %s)", a, i)
	f.line("call void @put(ptr %s, %%V %s, i1 false)", slot, item)
	if !f.block(s.Body) {
		f.line("br label %%next%s", id)
	}
	f.label("next" + id)
	f.line("%%inc%s = add i64 %s, 1", id, i)
	f.line("br label %%test%s", id)
	f.label("end" + id)
	f.line("call void @put(ptr %s, %%V zeroinitializer, i1 false)", hold)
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
// target triple and data layout. Only the CRT I/O entry points vary.
func Generate(p *ir.Program) ([]byte, error) {
	if err := Check(p); err != nil {
		return nil, err
	}
	var dst strings.Builder
	dst.WriteString(support)
	if runtime.GOOS == "windows" {
		dst.WriteString(windows)
	} else {
		dst.WriteString(posix)
	}
	globals := map[ir.Slot]string{}
	main := function{globals: globals}
	for _, s := range p.Globals {
		if s.Op != "set" {
			name := "@g" + strconv.Itoa(int(s.Slot))
			globals[s.Slot] = name
			fmt.Fprintf(&dst, "%s = internal global %%V zeroinitializer\n", name)
			fmt.Fprintf(&main.cleanup, "  call void @put(ptr %s, %%V zeroinitializer, i1 false)\n", name)
		}
		v := ir.Fold(s.Args[0], main.operation)
		main.line("call void @put(ptr %s, %%V %s, i1 %t)", globals[s.Slot], v, s.Op == "set")
	}
	for _, m := range p.Modules {
		for _, fn := range m.Functions {
			f := function{globals: globals}
			f.emit(&dst, m.ID, fn)
		}
	}
	dst.WriteString("\ndefine i32 @main() {\n  call void @init()\n")
	dst.WriteString(main.body.String())
	dst.WriteString("  %result = call %V @fn0_main()\n  call void @drop(%V %result)\n")
	dst.WriteString(main.cleanup.String())
	dst.WriteString("  ret i32 0\n}\n")
	return []byte(dst.String()), nil
}
