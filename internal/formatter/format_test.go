package formatter

import (
	"strings"
	"testing"
)

func TestSource(t *testing.T) {
	for _, tc := range []struct{ src, want string }{
		{`main()=>{let~ a=[ [ ] ] a [ ]=[1,2] a[0]=a[1]}`, `main() => {
    let~ a = [[]]
    a[] = [1, 2]
    a[0] = a[1]
}`},
		{`import d "std/dict"
main()=>{let~ x=d.new() x [ "a"+ "b" ]=1 print(x["ab"])}`, `import d "std/dict"
main() => {
    let~ x = d.new()
    x["a" + "b"] = 1
    print(x["ab"])
}`},
		{`type Token{span:Span}
type Span{start:int,end:int}
result(x) : result [ Token , string ] =>ok(Token(x))
main()=>{}`, `type Token { span: Span }
type Span { start: int, end: int }
result(x): result[Token, string] => ok(Token(x))
main() => {}`},
		{`type Item{start :int,text:string,valid:bool,extra}
main()=>{let t=Item{valid:true,extra:none,text:"hi",start:1}}`, `type Item { start: int, text: string, valid: bool, extra }
main() => {
    let t = Item { valid: true, extra: none, text: "hi", start: 1 }
}`},
		{" \t// 注释\r\n main ( )=>{let~ n= - 2 // hi\r\nprint( \"a // b\", n+1 ) }", `// 注释
main() => {
    let~ n = -2 // hi
    print("a // b", n + 1)
}`},
		{`layout base=>"<main>{{content}}</main>"
component title=>file"title.html"
view home layout base=>"{{component title}}"
app 80{GET "/"=>{ret 200 view home}}`, `layout base => "<main>{{content}}</main>"
component title => file "title.html"
view home layout base => "{{component title}}"
app 80 {
    GET "/" => {
        ret 200 view home
    }
}`},
		{`view hello=>file"missing.html"
app 80{GET "/"=>{ret 200 view hello}}`, `view hello => file "missing.html"
app 80 {
    GET "/" => {
        ret 200 view hello
    }
}`},
		{`view hello=>"<p>{{.name}}</p>" // heading
app 80{GET "/:name"(r)=>{ret 200 view hello,{name:r.name}}}`, `view hello => "<p>{{.name}}</p>" // heading
app 80 {
    GET "/:name" (r) => {
        ret 200 view hello, { name: r.name }
    }
}`},
		{`app 80{GET "/:id"(q)=>{if 1< -1{ret 400{}}else{ret 200{id:q . id,ok:true}}}}`, `app 80 {
    GET "/:id" (q) => {
        if 1 < -1 {
            ret 400 {}
        } else {
            ret 200 { id: q.id, ok: true }
        }
    }
}`},
		{`main()=>{let xs=[1,2,3] print(xs [1 .. ],(2- -1)*2)}`, `main() => {
    let xs = [1, 2, 3]
    print(xs[1..], (2 - -1) * 2)
}`},
		{`app 80{GET "/"=>{let c=chan() go{c<- -1}ret 200{n:<- c}}}`, `app 80 {
    GET "/" => {
        let c = chan()
        go {
            c <- -1
        }
        ret 200 { n: <-c }
    }
}`},
	} {
		formatted, err := Source(tc.src)
		if err != nil || formatted != tc.want+"\n" {
			t.Errorf("got %q, %v; want %q", formatted, err, tc.want)
		}
		again, err := Source(formatted)
		if err != nil || again != formatted {
			t.Errorf("not idempotent: %q, %v", again, err)
		}
	}
}

func FuzzFormat(f *testing.F) {
	f.Add("main()=>{print(1)}")
	f.Add("app 1{GET \"/\"=>{ret 200{a:\"//\"}}} // test")
	f.Fuzz(func(t *testing.T, s string) {
		formatted, err := Source(s)
		if err != nil {
			return
		}
		next, err := Source(formatted)
		if err != nil || formatted != next || !strings.HasSuffix(next, "\n") {
			t.Fatalf("%q => %q: %v", formatted, next, err)
		}
	})
}
