package lower_test

import (
	"bytes"
	"encoding/json"
	"path/filepath"
	"reflect"
	"slices"
	"strings"
	"testing"

	"github.com/goralang/Gora/internal/codegen"
	"github.com/goralang/Gora/internal/ir"
	"github.com/goralang/Gora/internal/lower"
	"github.com/goralang/Gora/internal/modules"
	"github.com/goralang/Gora/internal/native"
	"github.com/goralang/Gora/internal/sema"
)

func checked(t *testing.T, source string) *ir.Program {
	t.Helper()
	root := "../../examples"
	build, err := modules.LoadSource(filepath.Join(root, "entry.gr"), source)
	if err != nil {
		t.Fatal(err)
	}
	svc, err := sema.CheckDir(build.App, root)
	if err != nil {
		t.Fatal(err)
	}
	p, err := lower.Program(svc)
	if err != nil {
		t.Fatal(err)
	}
	return p
}

func TestResolvedSteps(t *testing.T) {
	p := checked(t, `import m "lib/node.gr"
import table "std/dict"
main() => {
    let x = m.Node("type","Token")
    if true {
        let x = m.Node { name:x.name, kind:"field" }
        print(x.name)
    }
    print(x.name,table.keys(table.new()),m.fields(),-9223372036854775808)
}`)
	body := p.Modules[len(p.Modules)-1].Functions[0].Body
	outer, inner := body[0], body[1].Body[0]
	a, b := outer.Args[0], inner.Args[0]
	ra, rb := a[len(a)-1], b[len(b)-1]
	if ra.Op != "record" || rb.Op != "record" || ra.Module != rb.Module || ra.Module == 0 || ra.Text != "Node" ||
		!slices.Equal(ra.Fields, []ir.Field{{Name: "kind", Kind: "string"}, {Name: "name", Kind: "string"}}) ||
		!slices.Equal(rb.Fields, []ir.Field{ra.Fields[1], ra.Fields[0]}) {
		t.Fatalf("record resolution: %+v %+v", ra, rb)
	}
	if outer.Slot == inner.Slot || b[0].Slot != outer.Slot || body[1].Body[1].Args[0][0].Slot != inner.Slot || body[2].Args[0][0].Slot != outer.Slot {
		t.Fatalf("shadowed bindings: %+v", body)
	}
	args := body[2].Args
	if args[1][0].Text != "std/dict.new" || args[1][1].Text != "std/dict.keys" || args[2][0].Op != "call" || args[2][0].Module != ra.Module ||
		len(args[3]) != 1 || args[3][0].Text != "-9223372036854775808" || body[3].Args[0][0].Op != "none" {
		t.Fatalf("resolved operands: %+v", args)
	}
}

func TestTypedResultsAndEvaluationOrder(t *testing.T) {
	p := checked(t, `type Bad { id:int }
f(x):result[int,Bad]=>{if x==0 {ret err(Bad(x))} ret ok(x)}
main()=>{f(7+3*4) ? {err(e)=>{print(e.id)} ok(v)=>{print(v)}}}`)
	f := p.Modules[0].Functions[0]
	if f.Result == nil || f.Result.Err != "Bad" || f.Body[0].Body[0].Args[0][2].Op != "typed_err" {
		t.Fatalf("typed result %+v", f)
	}
	match := p.Modules[0].Functions[1].Body[0]
	if match.Op != "match" || match.Body[0].Args[0][0].Slot != match.Slot || match.Else[0].Args[0][0].Slot != match.Alt {
		t.Fatalf("match arms %+v", match)
	}
	var order []string
	got := ir.Fold(match.Args[0], func(step ir.Step, args []string) string {
		order = append(order, step.Text)
		if len(args) == 0 {
			return step.Text
		}
		return step.Text + "(" + strings.Join(args, ",") + ")"
	})
	if got != "f(+(7,*(3,4)))" || strings.Join(order, " ") != "7 3 4 * + f" {
		t.Fatalf("got %s in order %v", got, order)
	}
}

// Round-trip the entire graph, including binary assets and deferred pages.
// Both emitters must work with only the serialized program, in either order.
func TestStandaloneProgram(t *testing.T) {
	for _, name := range []string{"channels", "site", "tree", "gorac"} {
		t.Run(name, func(t *testing.T) {
			root := "../../examples"
			build, err := modules.Load(filepath.Join(root, name+".gr"))
			if err != nil {
				t.Fatal(err)
			}
			svc, err := sema.CheckDir(build.App, root)
			if err != nil {
				t.Fatal(err)
			}
			p, err := lower.Program(svc)
			if err != nil {
				t.Fatal(err)
			}
			if name == "site" {
				if len(p.Pages) == 0 || len(p.Statics) == 0 || p.Routes[0].Constant == nil || p.Routes[1].Constant != nil {
					t.Fatal("missing folded/dynamic data")
				}
				p.Statics[0].Files[0].Data = []byte{0, 255, 128, 42}
				svc.Statics[0].Files[0].Name = "mutated"
				svc.Pages[0].Fields[0].Name = "mutated"
				svc.Source.Origins[0] = "mutated"
			}
			raw, err := json.Marshal(p)
			if err != nil || bytes.Contains(raw, []byte("mutated")) {
				t.Fatalf("independent graph: %v", err)
			}
			var copy ir.Program
			if err = json.Unmarshal(raw, &copy); err != nil {
				t.Fatal(err)
			}
			if err = copy.Verify(); err != nil {
				t.Fatal(err)
			}
			if !reflect.DeepEqual(*p, copy) {
				t.Fatal("IR lost information during encoding")
			}
			goSrc, err := codegen.Generate(p)
			if err != nil {
				t.Fatal(err)
			}
			cpp, err := native.Generate(&copy)
			if err != nil {
				t.Fatal(err)
			}
			if out, err := native.Generate(p); err != nil || !bytes.Equal(cpp, out) {
				t.Fatalf("native replay: %v", err)
			}
			if out, err := codegen.Generate(&copy); err != nil || !bytes.Equal(goSrc, out) {
				t.Fatalf("Go replay: %v", err)
			}
			after, err := json.Marshal(p)
			if err != nil || !bytes.Equal(raw, after) {
				t.Fatal("backend mutated input")
			}
		})
	}
}
