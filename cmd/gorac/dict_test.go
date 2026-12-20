package main

import (
	"bytes"
	"os/exec"
	"path/filepath"
	"testing"
)

func TestDictionaryCLI(t *testing.T) {
	root := t.TempDir()
	moduleFile(t, root, "names.gr", `import table "std/dict"
pub updated(input,k) => {
    let~ local=input
    local[k]=table.has(input,k)
    ret local
}`)
	entry := moduleFile(t, root, "main.gr", `import d "std/dict"
import names "names.gr"
new()=>42
key(k)=>{print("key") ret k}
item()=>{print("item") ret 7}
identity(v)=>v
main()=>{
    let~ x=d.new()
    let k=args()[0]
    x[key(k)]=item()
    let old=ok(x)
    let~ saved=d.new()
    saved=x
    let copy=names.updated(x,k)
    x[k]=9
    x[""]=none
    old ? {
        ok(v)=>{print(v[k],saved[k],copy[k],x[k],new())}
        err(e)=>{exit(2)}
    }
    print(join(d.keys(x),"|"),d.has(x,""),d.has(x,"other"))
    if len(args())>1 {x[identity(1)]=true}
}`)
	var out bytes.Buffer
	exe := filepath.Join(root, "dict.exe")
	if run([]string{"build", entry, "-o", exe}, &out, &out) != 0 {
		t.Fatal(out.String())
	}
	if got, err := exec.Command(exe, "中😀").CombinedOutput(); err != nil || string(got) != "key\nitem\n7 7 true 9 42\n中😀| true false\n" {
		t.Fatalf("dict: %s %v", got, err)
	}
	cmd := exec.Command(exe, "x", "bad")
	if got, err := cmd.CombinedOutput(); err == nil || cmd.ProcessState.ExitCode() != 1 || !bytes.Contains(got, []byte("Gora runtime error")) {
		t.Fatalf("dynamic key: %s %v", got, err)
	}
}
