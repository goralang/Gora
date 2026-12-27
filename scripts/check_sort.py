"""Exercise stable value and index sorting in the evaluator and the native runtime."""

import argparse
import json
from pathlib import Path
import tempfile

from check_http import free_port
from check_language import compare, errors
from check_scores import INTERNAL, post
from check_shutdown import exited, service
from diagnostics import marked
from evidence import SUFFIX
from runtime_cases import EMPTY, expect, verify_arch


IMPORT = 'import s "std/sort" '
FUNCTIONS = IMPORT + r'''
import n "std/num"
import other "order.gr"
id(x)=>x
show(xs)=>{
    let~ out=[]
    loop x in xs {out[]=n.format_int(x)}
    ret "["+join(out,",")+"]"
}
empty(xs:[bool]):[string]=>s.asc(xs)
bits(xs:[float])=>{
    let~ out=[]
    loop f in xs {out[]=n.float_bits(f)}
    ret show(out)
}
ranks()=>{
    let keys=[7,5,5,1]
    let codes=["泵😀","B","A","D"]
    let~ out=[]
    loop i,pos in other.byTotal(keys){out[]=codes[pos]}
    ret join(out,",")
}
snapshot()=>{
    let~ a=["b","a","b"]
    let copy=a
    let~ ordered=s.asc(a)
    let~ positions=s.indices_desc(a)
    a[0]="z"
    positions[0]=9
    ordered[1]="x"
    ret join(a,"")+join(copy,"")+join(ordered,"")+show(positions)
}
repair()=>{
    let~ a=[4,false,1]
    a[1]=2
    ret show(s.asc(a))
}
'''
PAIRS = [
    ('show(s.asc([]))', '[]'),
    ('show(empty([]))', '[]'),
    ('show(s.desc([false][..0]))', '[]'),
    ('show(s.indices([true][1..]))', '[]'),
    ('show(s.indices_desc([]))', '[]'),
    ('join(s.asc(["b"]),"|")', 'b'),
    ('show(s.desc([42]))', '[42]'),
    ('show(s.indices([1.0]))', '[0]'),
    ('show(s.indices_desc([""]))', '[0]'),
    ('show(s.asc([9223372036854775807,1,-9223372036854775808,0]))',
     '[-9223372036854775808,0,1,9223372036854775807]'),
    ('show(s.desc([1,-9223372036854775808,9223372036854775807,0]))',
     '[9223372036854775807,1,0,-9223372036854775808]'),
    ('show(s.indices([3,2,3,2,3,0,1]))', '[5,6,1,3,0,2,4]'),
    ('show(s.indices_desc([3,2,3,2,3,0,1]))', '[0,2,4,1,3,6,5]'),
    ('show(s.indices_desc([4,4,4,4,4]))', '[0,1,2,3,4]'),
    ('show(s.indices_desc([0.0,2.5,-0.0,2.5,-1.0]))', '[1,3,0,2,4]'),
    ('show(s.indices([0.0,2.5,-0.0,2.5,-1.0]))', '[4,0,2,1,3]'),
    ('bits(s.desc([-0.0,0.0,-0.0]))', '[-9223372036854775808,0,-9223372036854775808]'),
    ('bits(s.asc([0.0,-0.0,0.0]))', '[0,-9223372036854775808,0]'),
    (r'join(s.asc(["a\u0000x","a","","a\u0000","a","ab"]),"|")', '|a|a|a\0|a\0x|ab'),
    ('join(s.desc(["😀","中","é","é","好","A","a"]),"|")', '😀|好|中|é|é|a|A'),
    ('show(s.indices(["好","ab","a","a","好",""]))', '[5,2,3,1,0,4]'),
    ('show(s.indices_desc(["好","ab","a","a","好",""]))', '[0,4,1,2,3,5]'),
    ('show(s.desc(s.asc([8,2,1,3,3])))', '[8,3,3,2,1]'),
    ('show(s.asc(push([3,4],1)))', '[1,3,4]'),
    ('show(s.indices(s.asc([3,4,2])))', '[0,1,2]'),
    ('show(s.desc([0,true][..1]))', '[0]'),
    ('show(s.indices(id(["a","a","b"])))', '[0,1,2]'),
    ('ranks()', '泵😀,B,A,D'),
    ('snapshot()', 'zabbabaxb[9,2,1]'),
    ('repair()', '[1,2,4]'),
]
BAD = [
    ('E022', 'main()=>{print(s.#asc())}'),
    ('E022', 'main()=>{print(s.#indices(1,2))}'),
    ('E014', 'main()=>{print(s.desc(#2))}'),
    ('E014', 'main()=>{print(s.indices(#"str"))}'),
    ('E014', 'main()=>{print(s.indices([1])[0]#+"x")}'),
    ('E014', 'main()=>{print(s.asc([1])[0]#+"x")}'),
    ('E100', 'main()=>{print(s.asc([#true]))}'),
    ('E100', 'main()=>{print(s.desc([#none]))}'),
    ('E100', 'main()=>{print(s.indices([#[1]]))}'),
    ('E100', 'type T{v:int} main()=>{print(s.indices_desc([#T(1)]))}'),
    ('E100', 'main()=>{print(s.asc([1,#2.0]))}'),
    ('E100', 'main()=>{print(s.desc(["x","x"#=="x"]))}'),
    ('E100', 'main()=>{print(s.indices(push([0],#"a")))}'),
    ('E100', 'main()=>{let x=[1,false] print(s.indices_desc(#x))}'),
    ('E100', 'main()=>{print(s.asc([1,#true][1..]))}'),
    ('E100', 'main()=>{print(s.asc(push(s.indices(["x"]),#false)))}'),
    ('E097', 'f():[string]=>s.asc([#1]) main()=>{}'),
    ('E097', 'f():[float]=>s.#indices([0.0]) main()=>{}'),
    ('E096', 'f(x:[int])=>x main()=>{print(f(s.desc([#"x"])))}'),
    ('E071', 'type T{xs:[bool]} main()=>{print(T(s.asc([#1])))}'),
    ('E100', 'id(x)=>x app 80{GET "/"=>{ret 200 {x:s.#asc(id([true]))}}}'),
    ('E100', 'id(x)=>x app 80{GET "/"=>{ret 200 {x:s.#indices_desc(id([1,2.0]))}}}'),
    ('E014', 'id(x)=>x app 80{GET "/"=>{ret 200 {x:s.#desc(id(0))}}}'),
]
# Unused permutations still consume steps and the bytes compared. The
# second input has only two elements, so a slot-only charge would miss it.
for values in ("[" + ",".join(["1"] * 256) + "]", '["' + "x" * 8192 + '","' + "y" * 8192 + '"]'):
    BAD.append(("E018", 'app 80{GET "/"=>{let xs=' + values + ' loop ch in "' + "r" * 1024 +
                '"{let a=s.#indices(xs)} ret 200 {n:len(xs)}}}'))
FAULTS = [
    ('print(s.|desc(id(false)))', 'array, got bool'),
    ('print(s.|asc(id([true])))', 'int, float or string, got bool at index 0'),
    ('print(s.|indices(id([1.0,2])))', '[float], got int at index 1'),
    ('print(s.|indices_desc(["a","b",id(false)]))', '[string], got bool at index 2'),
    ('let~ a=[1,2] let b=s.asc(a) a[1]="x" print(s.|desc(a))', '[int], got string at index 1'),
]
SERVER = IMPORT + '''
let seed=["b","a","b"]
app PORT {
    GET "/" => { ret 200 {ready:true} }
    POST "/scores" (r) => {
        let inputs=r.json.scores
        let answers=chan()
        go {answers <- s.|indices_desc(inputs)}
        let sorted=<-answers
        if len(inputs)>=512 {
            loop x in "REPEATS"{let unused=s.#indices(inputs)}
        }
        ret 200 {seed:s.asc(seed), positions:sorted, original:seed}
    }
}
'''
REQUESTS = [
    ([7, 9, 7, 4], [1, 0, 2, 3]),
    ([1, "secret"], None),
    ([], []),
    ([1] * 1024, None),
    (["a" * 32, "b" * 32] * 256, None),
    (["", "中", "中", "😀"], [3, 1, 2, 0]),
]


def check_requests(exe, work, env):
    port = free_port()
    source = work / "server.gr"
    server = SERVER.replace("PORT", str(port)).replace("REPEATS", "r" * 720)
    text, error = marked(source.name, server,
                         ("R001", "type error: expected [int], got string at index 1"))
    text, limit = marked(source.name, text.replace("#", "|"), ("R004", "resource limit exceeded: request budget"))
    source.write_bytes(text.encode())
    binary = work / ("server" + SUFFIX)
    expect(work, exe, "check", "--warn-types", source.name)
    expect(work, exe, "build", source.name, "-o", binary, env=env)
    verify_arch(binary)
    with service([binary], port, EMPTY) as (proc, stop):
        for scores, positions in REQUESTS:
            raw = json.dumps({"scores": scores}).encode()
            if positions is None:
                post(port, raw, 500, INTERNAL, "worker error or request budget")
            else:
                post(port, raw, 200, {"positions": positions, "seed": ["a", "b", "b"],
                                     "original": ["b", "a", "b"]}, "stable sort")
        stop()
        exited(proc, error=error + limit * 2)


def check_sort(exe, work, env):
    work.mkdir()
    (work / "order.gr").write_bytes(b'import order "std/sort" pub byTotal(xs:[int]):[int]=>order.indices_desc(xs)')
    compare(exe, work, env, FUNCTIONS, *zip(*PAIRS))
    errors(exe, work, [(code, IMPORT + body) for code, body in BAD])
    source = work / "main.gr"
    source.write_bytes((IMPORT + 'f(x)=>s.asc(x) main()=>{print(f([1,2.0]))}').encode())
    expect(work, exe, "check", source.name)
    expect(work, exe, "--lang=en", "check", "--warn-types", source.name,
           error=b"[W001] main.gr:1:51 [50] element of f(x) expects int, got float\n"
                 b"  type required by std/sort.asc at main.gr:1:29 [28]\n")
    source.write_bytes((IMPORT + 'once()=>{print("once") ret [3,1,3]} main()=>{print(s.indices_desc(once()))}').encode())
    expect(work, exe, "run", source.name, env=env, output=b"once\n[0 2 1]\n")
    for body, detail in FAULTS:
        program = IMPORT + 'id(x)=>x main()=>{' + body + '}'
        text, error = marked(source.name, program, ("R001", "type error: expected " + detail))
        source.write_bytes(text.encode())
        expect(work, exe, "run", source.name, env=env, code=1, error=error)
    check_requests(exe, work, env)
    print("Verified stable value and index sorting, snapshots, diagnostics and worker recovery", flush=True)
    return [len(PAIRS), len(BAD), len(FAULTS), len(REQUESTS)]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        print(check_sort(args.compiler.resolve(), Path(tmp).resolve() / "sort", None))
