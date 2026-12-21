"""Frozen compile and runtime failures shared by both acceptance paths."""

EXTRA = [
    ("E006", 'let port=70000 app |port{GET "/"=>{ret 200 {}}}'),
    ("E015", 'f(n)=>9|/n app 80{GET "/"=>{let x=0 ret 200 {v:f(x)}}}'),
    ("E015", 'app 80{GET "/"=>{let n=2 ret 200 {v:10|%(n-2)}}}'),
    ("E016", 'app 80{GET "/"=>{ret 200 {x:9223372036854775807|+1}}}'),
    ("E016", 'app 80{GET "/"=>{ret 200 {x:-9223372036854775808|/ -1}}}'),
    ("E016", 'app 80{GET "/"=>{ret 200 {x:3037000500|*3037000500}}}'),
    ("E034", 'app 80{GET "/"=>{let xs=[1] ret 200 {x:xs|[1]}}}'),
    ("E034", 'import t "std/text" app 80{GET "/"=>{let s="😀" ret 200 {x:t.|byte_slice(s,0,2)}}}'),
    ("E035", 'app 80{GET "/"=>{let x=1 |x <- 2 ret 200 {}}}'),
    ("E036", 'main()=>{let x=|chan()}'),
    ("E037", 'app 80{GET "/"=>{let~ n=1 go {let y=|n} ret 200 {}}}'),
    ("E038", 'app 80{GET "/"=>{go {|go {}} ret 200 {}}}'),
    ("E039", 'app 80{POST "/"(q)=>{go {let b=q.|json} ret 200 {}}}'),
    ("E044", 'let x=|read_file("not-read") app 80{GET "/"=>{ret 200 {}}}'),
    ("E045", 'app 80{GET "/:file"(q)=>{let b=|read_file(q.file) ret 200 {}}}'),
    ("E046", 'view t=>|"<b>{{.x + bad}}</b>" app 80{GET "/"=>{ret 200 view t}}'),
    ("E047", 'view t=>"<p>{{.x}}</p>" app 80{GET "/"=>{ret 200 view |t}}'),
    ("E049", 'app 80{static "/files"=>|"missing"}'),
    ("E053", 'app 80{GET "/"=>{ret 200 view |missing}}'),
    ("E055", 'view x=>file |"../a.html" app 80{GET "/"=>{ret 200 view x}}'),
    ("E056", 'view x=>file |"absent.html" app 80{GET "/"=>{ret 200 view x}}'),
    ("E060", 'view x layout |missing=>"ok" app 80{GET "/"=>{ret 200 view x}}'),
    ("E061", 'view x=>|"{{component missing}}" app 80{GET "/"=>{ret 200 view x}}'),
    ("E062", 'layout base=>|"no slot" app 80{GET "/"=>{ret 200 {}}}'),
    ("E063", 'component a=>|"{{component a}}" app 80{GET "/"=>{ret 200 {}}}'),
    ("E065", 'component a=>"{{.x}}" view b=>|"{{component a y=.x}}" app 80{GET "/"=>{ret 200 {}}}'),
    ("E067", 'view x=>|"{{if .x}}" app 80{GET "/"=>{ret 200 {}}}'),
    ("E068", 'view x=>|"{{.}}" app 80{GET "/"=>{ret 200 {}}}'),
    ("E069", 'view x=>|"{{.x}}{{range .x}}{{.}}{{end}}" app 80{GET "/"=>{ret 200 {}}}'),
    ("E011", 'main()=>{if true{let x=1}print(|x)}'),
    ("E012", 'main()=>{let x=1 let |x=2}'),
    ("E014", 'main()=>{print(|len(1))}'),
    ("E014", 'main()=>{let x=[|{a:1}]}'),
    ("E014", 'main()=>{let x=read_file(|0)}'),
    ("E014", 'main()=>{let x=1 print(x|[..])}'),
    ("E014", 'main()=>{print(1|==true)}'),
    ("E016", 'main()=>{print(|9223372036854775808)}'),
    ("E018", 'f(n)=>{if n==0{ret 0}ret 1+|f(n-1)} app 80{GET "/"=>{ret 200 {x:f(128)}}}'),
    ("E019", 'main()=>{if |1{ret 0}}'),
    ("E020", 'f(x)=>{if x{ret 1}|} main()=>{}'),
    ("E022", 'f(x)=>x main()=>{print(|f())}'),
    ("E023", 'main()=>{ret 1 |print(2)}'),
    ("E026", 'main()=>{|1 ? {ok(x)=>ret x err(e)=>ret e}}'),
    ("E032", 'app 80{GET "/"(req)=>{ret 200 {x:req.|id}}}'),
    ("E042", 'type A{x:int} main()=>{let x=A{y:|1}}'),
    ("E044", 'import m "lib.gr" app 80{GET "/"=>{ret 200 {x:m.f()}}}', 'pub f()=>|args()'),
    ("E072", 'type A{b:B} type B{a:|A} main()=>{}'),
    ("E077", 'import x |"../escape.gr" main()=>{}'),
    ("E080", 'import x "lib.gr" import y |"./lib.gr" main()=>{}', 'pub f()=>1'),
    ("E083", 'import m "lib.gr" main()=>{print(m.|hidden())}', 'hidden()=>1'),
    ("E005", 'main()=>{let |=1}'),
    ("E007", 'app 80{GET |"/a//b"=>{ret 200 {}}}'),
    ("E008", 'app 80{GET "/"=>{ret |204 {}}}'),
    ("E010", 'type T{a:int,|a:int} main()=>{}'),
    ("E017", 'let~ x=0 f()=>{|x=1 ret x} main()=>{}'),
    ("E021", 'main()=>{print(|missing())}'),
    ("E024", 'main()=>{ok(1) ? {ok(x)=>{}|}}'),
    ("E025", 'main()=>{ok(1) ? {ok(x)=>{} |ok(y)=>{}}}'),
    ("E027", 'main()=>{let x=err(|1)}'),
    ("E028", 'app 80{GET "/"=>{ret 200 |1}}'),
    ("E029", 'type T{x:int} main()=>{print(T(1).|missing)}'),
    ("E030", 'app 80{GET |"/:json"=>{ret 200 {}}}'),
    ("E031", 'app 80{GET "/:x/a"=>{ret 200 {}} GET |"/b/:y"=>{ret 200 {}}}'),
    ("E033", 'main()=>{loop i in |1{}}'),
    ("E040", 'main()=>{let x=|Missing{a:1}}'),
    ("E041", 'type T{x:int,y:int} main()=>{let x=|T{x:1}}'),
    ("E043", '|main(x)=>{}'),
    ("E048", 'app 80{static "/pub"=>|"../assets"}'),
    ("E051", 'app 80{cors |"*"}'),
    ("E052", 'app 80{cors "http://example.org" cors |"http://example.org"}'),
    ("E054", 'view |t=>"ok" main()=>{}'),
    ("E059", 'view t=>file |"public/a.html" app 80{static "/p"=>"public"}'),
    ("E064", 'view t=>|"{{component}}" app 80{GET "/"=>{ret 200 view t}}'),
    ("E070", 'type T{x:|Missing} main()=>{}'),
    ("E073", 'f():result[int,|int]=>ok(1) main()=>{}'),
    ("E074", 'f():result[int,string]=>|1 main()=>{}'),
    ("E082", 'main()=>{print(|m.f())}'),
    ("E085", 'import m "lib.gr" type T{x:|m.Hidden} main()=>{}', 'type Hidden{x:int}'),
    ("E086", 'import m "lib.gr" main()=>{}', 'type Hidden{x:int} pub type Shown{x:|Hidden}'),
]


OVERFLOW = "R003", "arithmetic error: integer overflow"
ZERO = "R003", "arithmetic error: division by zero"
DEPTH = "R004", "resource limit exceeded: call depth"
SIZE = "R004", "resource limit exceeded: value size"
BOUNDARY = "R002", "index out of bounds: invalid UTF-8 boundary"
SLICE = "R002", "index out of bounds: invalid slice"
STRING = "R001", "type error: expected string, got int"
INT = "R001", "type error: expected int, got string"
INCOMPATIBLE = "R001", "type error: incompatible value"

EDGE_ERRORS = {
    "overflow": (22, 35, OVERFLOW),
    "divide": (25, 36, OVERFLOW),
    "zero": (28, 17, ZERO),
    "boundary": (31, 20, BOUNDARY),
    "deep": (16, 9, DEPTH),
    "nested": (39, 20, SIZE),
}


def runtime_error(file, line, column, reason):
    code, detail = reason
    return f"[{code}] {file}:{line}:{column} {detail}\n".encode()


def marked(file, source, reason):
    before, after = source.split("|")
    line = before.count("\n") + 1
    column = len(before.rsplit("\n", 1)[-1]) + 1
    return before + after, runtime_error(file, line, column, reason)


def program(body, at=None):
    prefix = ('import text "std/text" import dict "std/dict" import other "other.gr" type Box {x:int} '
              'typed(n):result[int,string]=>ok(n) id(x)=>x f(n)=>{if n==0 {ret 1} ret f(n-1)} ')
    if at:
        prefix = prefix.replace(at, "|" + at)
    return prefix + "main()=>{" + body + "}"


FAILURES = [
    (OVERFLOW, program("print(9223372036854775807|+1)")),
    (OVERFLOW, program("print(-9223372036854775808|-1)")),
    (OVERFLOW, program("print(4611686018427387904|*2)")),
    (ZERO, program("print(1|/0)")),
    (ZERO, program("print(1|%0)")),
    (OVERFLOW, program("print(-9223372036854775808 |/ -1)")),
    (("R002", "index out of bounds: index -1, length 1"), program("print([2]|[-1])")),
    (("R005", "invalid exit code"), program("|exit(256)")),
    (DEPTH, program("print(f(127))", at="f(n-1)")),
    (("R001", "type error: expected int, got bool"), program("print(id(true)|+1)")),
    (BOUNDARY, program('print(text.|byte_slice("中", 1, 2))')),
    (("R002", "index out of bounds: index 1, length 1"), program('print("中"|[1])')),
    (SLICE, program('print("😀"|[1..0])')),
    (STRING, program('print(|join(["a",id(3)],""))')),
    (STRING, program('print(id("x")|+1)')),
    (INCOMPATIBLE, program('print(id(2).|x)')),
    (("R002", "index out of bounds: index 2, length 1"), program('let~ a=[1] |a[2]=3')),
    (STRING, program('let~ d=dict.new() |d[id(1)]=2')),
    (INT, program('print(|Box(id("wrong")))')),
    (INT, program('print(typed("wrong"))', at="ok(n)")),
    (("R001", "type error: expected Box, got other.gr.Box"), program('let~ box=Box(4) |box=id(other.box(7))')),
    (SLICE, program('print("x"|[1..id(-9223372036854775808)])')),
    (("R004", "resource limit exceeded: container depth"),
     program('let~ x=[] loop i in "' + "x"*64 + '" {x=|[x]}')),
    (SIZE, program('let~ s="a" loop i in "' + "x"*25 + '" {s=s|+s}')),
]
