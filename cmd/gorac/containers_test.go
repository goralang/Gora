package main

import (
	"bytes"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
)

func TestContainerCLI(t *testing.T) {
	root := t.TempDir()
	moduleFile(t, root, "types.gr", `pub type Node {name:string}
pub checked(n):result[Node,string]=>ok(n)`)
	moduleFile(t, root, "lib.gr", `import m "types.gr"
pub tree()=>[[m.Node("field")]]`)
	entry := moduleFile(t, root, "main.gr", `import d "std/dict"
import model "types.gr"
import tree "lib.gr"
type Node {name:string}
index()=>{print("index") ret 0}
item()=>{print("item") ret "ok"}
main()=>{
    let~ table=d.new()
    table["nodes"]=tree.tree()
    let saved=[table]
    let~ row=table["nodes"][0]
    row[0]=Node("local")
    table["nodes"]=[row]
    let~ target=saved[0]["nodes"][0][0]
    if len(args())>0 {
        if args()[0]=="deep" {
            let~ xs=[]
            loop k in split(args()[1],"") {xs=[xs]}
            print(len(xs))
            exit(0)
        }
        if args()[0]=="expand" {
            let chunk=split(args()[1],"")
            let~ xs=[]
            loop k in split(args()[1],"") {xs[]=chunk}
            print(xs)
            exit(0)
        }
        if args()[0]=="bounds" {row[len(row)]=true}
        target=table["nodes"][0][0]
    }
    model.checked(target) ? {
        ok(node)=>{print(node.name,table["nodes"][0][0].name)}
        err(reason)=>{exit(2)}
    }
    let~ names=[1]
    names[index()]=item()
    print(join(names,""))
    let~ xs=[1,2]
    let savedSlice=xs[..1]
    let previous=ok(xs)
    let more=push(xs,[3])
    loop n in xs {
        xs[1]=9
        xs[]=n
    }
    xs[0]=7
    previous ? {
        ok(before)=>{print(before,savedSlice,more,xs)}
        err(reason)=>{exit(2)}
    }
    let~ self=d.new()
    self["v"]=1
    self["old"]=self
    self["v"]=2
    print(self["old"]["v"],self["v"],d.has(self["old"],"old"))
    let~ branch=[]
    branch[]=1
    branch[]=branch
    branch[]=branch
    branch[]=branch
    print(len(branch),len(branch[3]),len(branch[2]))
}`)
	exe := filepath.Join(root, "containers.exe")
	var out bytes.Buffer
	if run([]string{"build", entry, "-o", exe}, &out, &out) != 0 {
		t.Fatal(out.String())
	}
	want := "field local\nindex\nitem\nok\n[1 2] [1] [1 2 [3]] [7 9 1 2]\n1 2 false\n4 3 2\n"
	if got, err := exec.Command(exe).CombinedOutput(); err != nil || string(got) != want {
		t.Fatalf("%v: %s", err, got)
	}
	if got, err := exec.Command(exe, "deep", strings.Repeat("x", 63)).CombinedOutput(); err != nil || string(got) != "1\n" {
		t.Fatalf("depth 64: %v %s", err, got)
	}
	for _, args := range [][]string{{"bounds"}, {"identity"}, {"expand", strings.Repeat("x", 1024)}, {"deep", strings.Repeat("x", 64)}} {
		cmd := exec.Command(exe, args...)
		got, err := cmd.CombinedOutput()
		if err == nil || cmd.ProcessState.ExitCode() != 1 || !bytes.Contains(got, []byte("Gora runtime error")) {
			t.Fatalf("%v: %v %s", args, err, got)
		}
	}
}
