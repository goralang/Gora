package codegen

import "testing"

// The same HTTP contract must hold for v0.2 inline pages and named views.
// "view" was already legal as both a function and a variable name.
func TestInlineGreeting(t *testing.T) {
	testService(t, `
view() => ({ ok: true })
app 8080 {
    GET "/" => { ret 200 html "<h1>你好，{{.name}}</h1>", { name: "Gora" } }
    GET "/hello/:name" (req) => { ret 200 html "<h1>你好，{{.name}}</h1>", { name: req.name } }
    GET "/hi/:name" (req) => { ret 201 html "<h1>你好，{{.name}}</h1>", { name: req.name } }
    GET "/function" => { ret 200 view() }
    GET "/variable" => { let view = { ok: true } ret 200 view }
}`, "greeting_test.go")
}
