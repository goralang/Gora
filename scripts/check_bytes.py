"""Binary data must round-trip independently of the text and JSON decoders."""
from pathlib import Path

from check_language import errors
from runtime_cases import EMPTY, expect


SOURCE = Path(__file__).resolve().parent / "testdata/llvm/bytes.gr"
LIMIT = 16 << 20
BASIC = """bytes 7 228 184 173 2
true {true 😀} {false invalid UTF-8}
{true } {true <bytes 0>}
{false expected byte in 0..255} {false expected byte in 0..255} {false expected byte in 0..255}
{false expected JSON data} {false invalid UTF-8}
{false expected a file path and bytes}
129 {false invalid UTF-8}
<bytes 11> {true none}
""".encode()


def check_bytes(exe, work, build):
    work.mkdir()
    errors(exe, work, [
        ("E014", 'import b "std/bytes" main()=>{print(b.to_text(#"x"))}'),
        ("E014", 'import b "std/bytes" main()=>{let~ x=b.from_text("A") x[#0]=0}'),
        ("E014", 'import f "std/fs" main()=>{print(f.write_bytes("out.dat",#1))}'),
        ("E044", 'import b "std/bytes" app 80{GET "/"=>{let x=b.#from_text("x") ret 200 {}}}'),
        ("E044", 'import f "std/fs" app 80{GET "/"=>{let x=f.#read_bytes("x") ret 200 {}}}'),
    ])
    expect(work, exe, "check", "--warn-types", SOURCE)
    binary = build(("bytes-test", SOURCE))
    src, dest = work / "in.dat", work / "out.dat"
    dest.write_bytes(b"keep")
    src.write_bytes(b"\0\xff")
    expect(work, binary, "basic", output=BASIC)
    if (work / "combined.dat").read_bytes() != b"\0\xff\x80\x01" + "中😀".encode() or dest.read_bytes() != b"keep":
        raise AssertionError("wrong concatenation or failed write changed destination")
    expect(work, binary, "bounds", code=1, env=EMPTY,
           error=b"[R002] bytes.gr:31:16 index out of bounds: index 1, length 1\n")
    for data in (b"", bytes(range(256)) * 65, bytes(range(256)) * (LIMIT // 256)):
        src.write_bytes(data)
        if len(data) == LIMIT:
            expect(work, binary, "large", output=b"16777216 0 255\n{false data too large}\n{true none}\n")
        else:
            expect(work, binary, "copy", output=b"{true none}\n")
        if dest.read_bytes() != data:
            raise AssertionError(f"binary round-trip failed for {len(data)} bytes")
    with src.open("ab") as stream:
        stream.write(b"x")
    dest.write_bytes(b"keep")
    expect(work, binary, "copy", output=b"{false file too large}\n")
    if dest.read_bytes() != b"keep":
        raise AssertionError("oversize input replaced the output")
    print("Verified binary data, UTF-8 boundaries and file size limits", flush=True)
