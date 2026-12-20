package frontendtest

import (
	"strings"
	"testing"

	"github.com/goralang/Gora/internal/lexer"
	"github.com/goralang/Gora/internal/parser"
)

func TestTokenDifferences(t *testing.T) {
	tokens, err := lexer.Scan("x")
	if err != nil {
		t.Fatal(err)
	}
	for _, input := range []string{
		`[["x",0]]`, `[["y",0],["",1]]`, `[["x",0],["",2]]`, `[["x",false],["",1]]`,
	} {
		if CheckTokens(tokens, []byte(input+"\n")) == nil {
			t.Errorf("accepted %s", input)
		}
	}
}

func TestASTDifferences(t *testing.T) {
	root, err := parser.Parse("main()=>{}")
	if err != nil {
		t.Fatal(err)
	}
	const tree = `{"Functions":[{"Name":"main","Offset":0,"Public":false,"Body":{"End":9}}]}` + "\n"
	if nodes, err := CheckAST(root, []byte(tree)); err != nil || nodes != 3 {
		t.Fatalf("got %d objects, %v", nodes, err)
	}
	for _, tc := range []struct{ old, new, path string }{
		{`"End":9`, `"End":8`, "$.Functions[0].Body.End"},
		{`"Offset":0,`, "", "$.Functions[0].Offset"},
		{`"Public":false`, `"Public":0`, "$.Functions[0].Public"},
		{`"End":9`, `"End":9,"Statements":[]`, "$.Functions[0].Body.Statements"},
		{"\n", "", "LF-terminated"},
		{"\n", "\n{}\n", "LF-terminated"},
	} {
		data := strings.Replace(tree, tc.old, tc.new, 1)
		if _, err := CheckAST(root, []byte(data)); err == nil || !strings.Contains(err.Error(), tc.path) {
			t.Errorf("got %v, want difference at %s", err, tc.path)
		}
	}
}
