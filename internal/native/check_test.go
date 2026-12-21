package native_test

import (
	"errors"
	"testing"

	"github.com/goralang/Gora/internal/diag"
	"github.com/goralang/Gora/internal/ir"
	"github.com/goralang/Gora/internal/native"
	"github.com/goralang/Gora/internal/value"
)

func TestRuntimeCoverage(t *testing.T) {
	// Probe the capability table independently of the IR verifier. New
	// operations must either get a native binding or an explicit diagnostic.
	for _, ops := range []map[string]int{value.Arity, value.Effects} {
		for name := range ops {
			stmt := ir.Stmt{Op: "print", Args: []ir.Expr{{{Op: "intrinsic", Text: name}}}}
			if name == "exit" || name == "print" {
				stmt = ir.Stmt{Op: name}
			}
			if err := native.Check(&ir.Program{Globals: ir.Block{stmt}}); err != nil {
				t.Errorf("%s: %v", name, err)
			}
		}
	}
	bad := ir.Step{Op: "intrinsic", Text: "future", At: 42}
	branch := ir.Stmt{Op: "if", Else: ir.Block{{Op: "respond", Args: []ir.Expr{{bad}}}}}
	p := &ir.Program{Routes: []ir.Route{{Body: ir.Block{branch}}}}
	var d *diag.Error
	if err := native.Check(p); !errors.As(err, &d) || d.Code != "E088" || d.Offset != 42 || d.Arg != "future" {
		t.Fatalf("capability error: %v", err)
	}
}
