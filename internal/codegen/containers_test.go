package codegen

import "testing"

func TestContainerService(t *testing.T) {
	testService(t, `import d "std/dict"
type Node {name:string}
rewrite(items) => {
    let~ retItems=items
    retItems[0]=Node("copy")
    ret retItems
}
lookup(name) => {
    let~ rows=[[Node(name)],[]]
    let~ byName=d.new()
    byName[name]=rows
    let all=[byName]
    let~ local=rows[0]
    local[]=Node("second")
    rows[0]=local
    let changed=rewrite(local)
    let~ keys=[]
    loop v in rows[0] {keys[]=v.name}
    ret {old:all[0][name],rows:rows,other:changed,names:keys}
}
app 80 {
    GET "/static" => {ret 200 lookup("中")}
    GET "/dynamic/:key" (r) => {ret 200 lookup(r.key)}
    POST "/chars" (r) => {
        let~ chars=[]
        loop ch in r.json.s {chars[]=ch}
        ret 200 {chars:chars}
    }
    POST "/bounds" (r) => {
        let~ xs=[1]
        xs[r.json.n]=2
        ret 200 {xs:xs}
    }
    POST "/depth" (r) => {
        let~ xs=[]
        loop n in split(r.json.s,"") {xs=[xs]}
        ret 200 {n:len(xs)}
    }
    POST "/list" (r) => {
        let~ xs=r.json.items
        xs[]=3
        ret 200 {items:xs}
    }
    GET "/limit" (r) => {
        let~ xs=[1]
        loop n in split("12345678901234567890","") {xs=[xs,xs]}
        ret 200 {items:xs}
    }
    GET "/channel" => {
        let~ a=[]
        a[]=1
        a[]=2
        a[]=3
        let ch=chan()
        let back=chan()
        go {
            let~ b=<-ch
            b[]=5
            b[0]=9
            back <- b
        }
        ch <- a
        a[]=4
        ret 200 {a:a,b:<-back}
    }
}`, "containers_test.go")
}
