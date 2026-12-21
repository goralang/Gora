package codegen

import (
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"

	"github.com/goralang/Gora/internal/lower"
	"github.com/goralang/Gora/internal/modules"
	"github.com/goralang/Gora/internal/sema"
)

// Compile the documented example together with additional runtime edge cases.
func TestRequests(t *testing.T) {
	src, err := os.ReadFile("../../examples/requests.gr")
	if err != nil {
		t.Fatal(err)
	}
	channels, err := os.ReadFile("../../examples/channels.gr")
	if err != nil {
		t.Fatal(err)
	}
	helpers, routes, ok := strings.Cut(string(channels), "app 8080 {")
	if !ok {
		t.Fatal("missing channels app")
	}
	texts, err := os.ReadFile("../../examples/text.gr")
	if err != nil {
		t.Fatal(err)
	}
	types, textRoutes, ok := strings.Cut(string(texts), "app 8080 {")
	if !ok {
		t.Fatal("missing text app")
	}
	source := `type Entry { label:string, n:int, valid:bool, extra }
` + types + helpers + strings.TrimSuffix(strings.TrimSpace(string(src)), "}") + `
 GET "/length" => {
   let s="中😀"
   ret 200 {bytes:byte_len(s),points:len(s),last:s[1],prefix:byte_len(s[..1])}
 }
 POST "/length" (r) => {
   let s=r.json.text
   ret 200 {bytes:byte_len(s),points:len(s),last:s[1],prefix:byte_len(s[..1])}
 }
 POST "/fields" (r) => {
   ret 200 Entry(r.json.label,r.json.n,r.json.valid,none)
 }
 POST "/named" (r) => {
   ret 200 Entry {valid:r.json.valid,n:r.json.n,extra:none,label:r.json.label}
 }
 POST "/slice" (r) => {
 let s=r.json.text
 let xs=split("a,b,c",",")
 let t=Token {val:none,kind:"word"}
 ret 200 {absent:r.json["unknown"]==none, blank:t.val, count:len(s), prefix:s[..2], last:s[2], seq:join(push(xs[1..],"d"),"-")}
 }
 GET "/user/me" => {ret 200 {name:"me"}}
 GET "/pair/:team/:member" (ctx) => {ret 200 {team:ctx.team,member:ctx.member}}
 POST "/user/:id" (q) => {
   if q.id=="skip" {ret 200 {ignored:true}}
   let~ n=q.json.n
   n=n+1
   ret 200 {id:q.id, original:q.json.n, next:n}
 }
 POST "/raw" (q) => {ret 200 q.json}
 GET "/bad" (q) => {ret 200 {x:1/0}}
 GET "/orphan" => {let ch=chan() go {ch <- 1} ret 200 {}}
 GET "/blocked" => {let ch=chan() ret 200 {x:<-ch}}
 GET "/broken" => {let ch=chan() go {ch <- 1/0} ret 200 {x:<-ch}}
 GET "/closed" => {let ch=chan() close(ch) close(ch) loop x in ch {ret 500 {}} ret 200 {}}
 GET "/fan" => {
 let ch=chan()
 loop n in [1,2,3] {go {ch <- n}}
 let~ sum=0
 loop i in [1,2,3] {sum=sum+ <-ch}
 ret 200 {sum:sum}
 }
 POST "/first" (q) => {ret 200 {first:q.json.items[0]}}
 ` + strings.TrimSuffix(strings.TrimSpace(textRoutes), "}") + routes
	testService(t, source, "http_test.go")
}

func TestDictionaryService(t *testing.T) {
	testService(t, `import d "std/dict"
lookup(k) => {
    let~ x=d.new()
    x[k]=2
    let old=x
    let keys=d.keys(x)
    x["empty"]=none
    x[k]=4
    ret {first:old[k],last:x[k],before:keys,after:d.keys(x),present:d.has(x,"empty"),missing:x["absent"]==none}
}
app 80 {
    GET "/static" => {ret 200 lookup("中")}
    GET "/dynamic/:key" (r) => {ret 200 lookup(r.key)}
    GET "/channel" => {
        let ch=chan()
        let reply=chan()
        go {
            let v=<-ch
            let~ copy=v
            copy["name"]=3
            reply <- v["name"]+copy["name"]
        }
        let~ x=d.new()
        x["name"]=1
        ch <- x
        x["name"]=2
        ret 200 {value:x["name"],sum:<-reply}
    }
    POST "/key" (r) => {ret 200 lookup(r.json.key)}
    POST "/value" (r) => {
        let~ x=d.new()
        x["a"]=r.json.value
        ret 200 {value:x["a"]}
    }
    POST "/object" (r) => {
        let~ x=r.json
        x["a"]=1
        ret 200 {}
    }
    POST "/limit" (r) => {
        let~ x=d.new()
        let text=r.json.value
        loop k in split(r.json.keys,"") {x[k]=text}
        ret 200 {}
    }
}`, "dict_test.go")
}

func TestSite(t *testing.T) {
	src, err := os.ReadFile("../../examples/site.gr")
	if err != nil {
		t.Fatal(err)
	}
	testService(t, string(src), "site_test.go")
}

func testService(t *testing.T, source, testFile string) {
	t.Helper()
	testServiceDir(t, source, testFile, "../../examples")
}

func testServiceDir(t *testing.T, source, testFile, root string) {
	t.Helper()
	build, err := modules.LoadSource(filepath.Join(root, "main.gr"), source)
	if err != nil {
		t.Fatal(err)
	}
	service, err := sema.CheckDir(build.App, root)
	if err != nil {
		t.Fatal(err)
	}
	program, err := lower.Program(service)
	if err != nil {
		t.Fatal(err)
	}
	code, err := Generate(program)
	if err != nil {
		t.Fatal(err)
	}
	dir := t.TempDir()
	test, err := os.ReadFile(filepath.Join("testdata", testFile))
	if err != nil {
		t.Fatal(err)
	}
	for name, data := range map[string][]byte{"main.go": code, "http_test.go": test} {
		if err := os.WriteFile(filepath.Join(dir, name), data, 0600); err != nil {
			t.Fatal(err)
		}
	}
	args := []string{"test", "-timeout=30s"}
	if os.Getenv("GORA_RACE") == "1" {
		args = append(args, "-race")
	}
	cmd := exec.Command("go", append(args, "main.go", "http_test.go")...)
	cmd.Dir = dir
	if output, err := cmd.CombinedOutput(); err != nil {
		t.Fatalf("%v: %s", err, output)
	}
}

func TestHTMLRuntime(t *testing.T) {
	// A later print also defers the first route to runtime.
	testService(t, `app 8080 {
		GET "/" => {ret 200 html "<b>{{.value}}</b>", {value: "<&"}}
		POST "/page" (req) => {
			if req.json.mode == "json" {ret 200 {ok: true}}
			if req.json.mode == "empty" {ret 404 html ""}
			ret 201 html "<a href=\"{{.url}}\">{{.label}}</a>", {url: req.json.url, label: req.json.label}
		}
		GET "/task" => {
			let ch = chan()
			go { ch <- "a&b" }
			ret 200 html "<p>{{.x}}</p>", {x: <-ch}
		}
		GET "/log" => {print("visited") ret 200 {}}
	}`, "page_test.go")
}

func TestStaticCORS(t *testing.T) {
	testService(t, `app 80 {
		cors "https://APP.example.com:443"
		GET "/" => {ret 200 {ok:true}}
		cors "http://localhost:8000"
	}`, "cors_test.go")
}
