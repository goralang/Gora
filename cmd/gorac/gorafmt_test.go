package main

import (
	"bytes"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"

	"github.com/goralang/Gora/internal/diag"
	"github.com/goralang/Gora/internal/formatter"
	"github.com/goralang/Gora/internal/formatter/testcases"
)

func TestGoraFormatter(t *testing.T) {
	dir := t.TempDir()
	entry := filepath.Join("..", "..", "examples", "gorafmt", "main.gr")
	exe := filepath.Join(dir, "gorafmt.exe")
	var log bytes.Buffer
	if run([]string{"build", entry, "-o", exe}, &log, &log) != 0 {
		t.Fatal(log.String())
	}
	const name = "test.gr"
	path := filepath.Join(dir, name)
	write := func(src string) {
		t.Helper()
		if err := os.WriteFile(path, []byte(src), 0600); err != nil {
			t.Fatal(err)
		}
	}
	call := func(args ...string) (int, string, string) {
		t.Helper()
		before, err := os.ReadFile(path)
		if err != nil {
			t.Fatal(err)
		}
		cmd := exec.Command(exe, args...)
		cmd.Dir = dir
		cmd.Env = append(os.Environ(), "PATH=")
		var out, stderr bytes.Buffer
		cmd.Stdout, cmd.Stderr = &out, &stderr
		if err := cmd.Run(); cmd.ProcessState == nil {
			t.Fatal(err)
		}
		if after, err := os.ReadFile(path); err != nil || !bytes.Equal(before, after) {
			t.Fatalf("%q modified input: %v", args, err)
		}
		return cmd.ProcessState.ExitCode(), out.String(), stderr.String()
	}
	expect := func(code int, stdout, stderr string, args ...string) {
		t.Helper()
		status, out, diag := call(args...)
		if code != status || stdout != out || stderr != diag {
			t.Fatalf("%q: got %d %.200q %.200q, want %d %.200q %.200q", args, status, out, diag, code, stdout, stderr)
		}
	}

	cases := []string{
		"", "\n", " \t// 中😀 \t\r\n\n \n // last  ", "//\u3000\t\r\n",
		"// 中文😀\r\nmain()=>{let~ n= - 2 // 数值\r\nprint(\"a // b\",n+1)}",
		"main()=>{let x=[1,\n\n\n// hi\n 2]//tail\nprint(x [ 0 ])}",
		`main()=>{let~ a=[ [ ] ] a [ ]=[1,2] a[0]=a[1] print(a[1 .. ],(2- -1)*2)}`,
		`import d "std/dict" main()=>{let~ x=d.new() x["a"+"b"]=1 print(x["ab"])}`,
		`import m "missing.gr" pub type T {if:m.User,ok} pub f(a):result[T,string]=>ok(T{if:a,ok:true})`,
		`type T {x:int} main()=>{let t=T{x:1} loop n in [1,2] {if n< -1 {print(n)}else if false{}else{print(t.x)}}}`,
		`view home layout base=>file"missing.html" layout base=>"{{content}}" component icon=>"!" app port {GET "/"(r)=>{ret 200 view home,{a:r.name}}}`,
		`app 80{GET "/"=>{let c=chan() go{c<- -1 close(c)}ret 200{n:<- c}}}`,
		`app 80{cors "http://[::1]:8080" static "/assets"=>"missing" POST "/:id"(q)=>{ret 201 html "<b>ok</b>"}}`,
		`app 1{GET "\u002fuser\/:id" (r)=>{ret 200 {msg:"\u4e2d // \"x\""}}}`,
		`main()=>{items[0]?{ok(u)=>ret u err(e)=>{exit(1)}}}`,
		`f()=>1 pub g()=>2`,
		`a(x)=>x b(x)=>x main()=>{print({x:{x:1},y:2})}`,
		`app 1{static "/assets"=>"www" GET "/assets/favicon"=>{ret 200 {}}}`,
		`main()=>{let x=` + strings.Repeat("(", 255) + "1" + strings.Repeat(")", 255) + "}",
	}
	for _, tc := range testcases.Cases {
		cases = append(cases, tc.Source)
	}
	for _, src := range cases {
		want, err := formatter.Source(src)
		if err != nil {
			t.Fatalf("invalid fixture %q: %v", src, err)
		}
		write(src)
		expect(0, want, "", name)
		if src != want {
			expect(1, name+"\n", "", "--check", name)
		}
		write(want)
		expect(0, want, "", name)
		expect(0, "", "", "--check", name)
	}

	for _, src := range []string{
		`main()=>{print("中😀") @}`, `main()=>{print("abc)}`, `main()=>{print("中😀")`,
		`main()=>{print("\q")}`, "main()=>{\r\n// 位置😀\r\nlet x=}\r\n",
		`pub main()=>{}`, `pub type T{x:int,x}`, `f(x,x)=>x`, `main()=>{print({a:1,a:2})}`,
		`main()=>{let x=[1,]}`, `main()=>{let x=01}`, `main()=>{a[1..]=3}`,
		`main()=>{read()?{ok(x)=>ret x}}`, `main()=>{f()?{err(a)=>{} err(b)=>{}}}`,
		`app 0{}`, `app 1{GET "x"=>{}}`, `app 1{GET "/:json"=>{}}`,
		`app 1{GET "/"=>{ret 204 {}}}`, `app 80{GET "/"=>{}GET "/"=>{}}`,
		`app 80{GET "/a/:x"=>{}GET "/:y/b"=>{}}`, `app 1{static "/css"=>"../public"}`,
		`app 1{cors "http://127.1" GET "/"=>{}}`, `app 1{cors "https://a" cors "HTTPS://A:443"}`,
		`main()=>{let x=` + strings.Repeat("(", 256) + "1" + strings.Repeat(")", 256) + "}",
		`main()=>{let x=` + strings.Repeat("-", 256) + "1}",
		`main()=>{let x=` + strings.Repeat("[", 256) + "1" + strings.Repeat("]", 256) + "}",
		`main()=>{` + strings.Repeat("if true {}else ", 256) + "{}}",
		`main()=>{` + strings.Repeat("if true {", 256) + strings.Repeat("}", 257),
	} {
		_, err := formatter.Source(src)
		d, ok := err.(*diag.Error)
		if !ok {
			t.Fatalf("expected diagnostic for %q: %v", src, err)
		}
		prefix, _, _ := strings.Cut(d.Render(name, src, "en"), "  ")
		write(src)
		for _, args := range [][]string{{name}, {"--check", name}} {
			status, out, stderr := call(args...)
			if status != 1 || out != "" || !strings.HasPrefix(stderr, prefix+" [") {
				t.Fatalf("%q %q: got %d %.200q %.200q, want %s", src, args, status, out, stderr, prefix)
			}
		}
	}
	// The first scan fits. Adding indentation and line breaks pushes the
	// second scan past 131072 tokens, even without retaining those tokens.
	write("main()=>{" + strings.Repeat("print(1)", 26213) + "}")
	expect(1, "", "[E018] test.gr:26214:13 [340780, 340781)\n", name)

	write(string([]byte{0xff}))
	expect(1, "", "test.gr: invalid UTF-8\n", name)
	expect(1, "", "missing.gr: expected a regular file\n", "--check", "missing.gr")
	for _, args := range [][]string{nil, {"--check"}, {"-w", name}, {name, name}, {"--check", name, name}, {"test.txt"}, {"--bad.gr"}} {
		expect(2, "", "usage: gorafmt [--check] FILE.gr\n", args...)
	}
}

// Exercise the second pass with changes a correct renderer will never emit.
func TestGoraFormatterVerify(t *testing.T) {
	dir := t.TempDir()
	for _, name := range []string{"lexer.gr", "model.gr"} {
		data, err := os.ReadFile(filepath.Join("..", "..", "examples", "gorafmt", name))
		if err != nil {
			t.Fatal(err)
		}
		moduleFile(t, dir, name, string(data))
	}
	entry := moduleFile(t, dir, "main.gr", `import lexer "lexer.gr"
main() => {
    lexer.scan(args()[0]) ? {
        err(d) => {exit(1)}
        ok(tokens) => {
            lexer.verify(args()[1], tokens) ? {
                err(d) => {print(d.code, d.span.start, d.span.end)}
                ok(matches) => {print(matches)}
            }
        }
    }
}`)
	exe := filepath.Join(dir, "verify.exe")
	var log bytes.Buffer
	if run([]string{"build", entry, "-o", exe}, &log, &log) != 0 {
		t.Fatal(log.String())
	}
	for _, tc := range []struct{ before, after, want string }{
		{"", "\n", "true"},
		{" a // 中😀 \t\r\n b ", "a// 中😀\nb", "true"},
		{"a // first\nb", "a b // first", "false"},
		{"// a\n// b", "// b\n// a", "false"},
		{"// x\u3000", "// x", "false"},
		{`"\u0041"`, `"A"`, "false"},
		{"< -", "<-", "false"},
		{"a b", "a", "false"},
		{"a", "a b", "false"},
		{"a", "a @", "E001 2 3"},
		{"a", "a \"", "E002 2 3"},
	} {
		cmd := exec.Command(exe, tc.before, tc.after)
		if out, err := cmd.CombinedOutput(); err != nil || string(out) != tc.want+"\n" {
			t.Errorf("verify %q -> %q: got %q, %v, want %s", tc.before, tc.after, out, err, tc.want)
		}
	}
}
