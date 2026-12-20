// Package testcases holds shared inputs and golden outputs for both formatters.
package testcases

// Cases omit the mandatory final LF in Want for readable raw string literals.
var Cases = []struct{ Source, Want string }{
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
}
