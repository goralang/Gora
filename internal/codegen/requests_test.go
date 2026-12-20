package codegen

import (
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"

	"github.com/goralang/Gora/internal/parser"
	"github.com/goralang/Gora/internal/sema"
)

// Compile the documented example together with additional runtime edge cases.
func TestRequests(t *testing.T) {
	src, err := os.ReadFile("../../examples/requests.gr")
	if err != nil {
		t.Fatal(err)
	}
	source := strings.TrimSuffix(strings.TrimSpace(string(src)), "}") + `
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
 }`
	tree, err := parser.Parse(source)
	if err != nil {
		t.Fatal(err)
	}
	service, err := sema.Check(tree)
	if err != nil {
		t.Fatal(err)
	}
	code, err := Generate(service)
	if err != nil {
		t.Fatal(err)
	}
	dir := t.TempDir()
	test, err := os.ReadFile("testdata/http_test.go")
	if err != nil {
		t.Fatal(err)
	}
	for name, data := range map[string][]byte{"main.go": code, "http_test.go": test} {
		if err := os.WriteFile(filepath.Join(dir, name), data, 0600); err != nil {
			t.Fatal(err)
		}
	}
	args := []string{"test"}
	if os.Getenv("GORA_RACE") == "1" {
		args = append(args, "-race")
	}
	cmd := exec.Command("go", append(args, "main.go", "http_test.go")...)
	cmd.Dir = dir
	if output, err := cmd.CombinedOutput(); err != nil {
		t.Fatalf("%v: %s", err, output)
	}
}
