package value

// Effects describes runtime-only operations. A negative arity denotes variadic print.
var Effects = map[string]int{
	"std/data.kind": 1, "std/data.encode": 1, "std/data.decode_string": 1, "std/data.render_html": 2,
	"std/fs.read_local": 2, "std/fs.read_tree": 3,
	"read_file": 1, "write_file": 2, "args": 0, "exit": 1, "print": -1,
	"std/io.write_stdout": 1, "std/io.write_stderr": 1,
	"std/fs.read_lines": 1, "std/fs.write_lines": 2,
}
