package main

import (
	"bytes"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
)

func TestOutputStreams(t *testing.T) {
	dir := t.TempDir()
	moduleFile(t, dir, "helper.gr", `import streams "std/io"
pub report(s)=>streams.write_stderr(s)`)
	entry := moduleFile(t, dir, "main.gr", `import io "std/io"
import helper "helper.gr"
write_stdout()=>"local"
send(s)=>io.write_stdout(s)
main()=>{
    helper.report("warning\r\n") ? {
        ok(done)=>{if done!=none {exit(2)}}
        err(e)=>{exit(3)}
    }
    if len(args())>0 {
        send(123) ? {ok(done)=>{exit(4)} err(reason)=>{print(reason) exit(1)}}
    }
    send("中😀\r\n\u0000"+write_stdout()) ? {
        ok(done)=>{if done!=none {exit(5)}}
        err(e)=>{exit(6)}
    }
}`)
	exe := filepath.Join(dir, "output.exe")
	for _, args := range [][]string{{"check", entry}, {"emit", entry}, {"build", entry, "-o", exe}} {
		var out, stderr bytes.Buffer
		if run(args, &out, &stderr) != 0 || stderr.Len() != 0 || (args[0] != "emit" && out.Len() != 0) {
			t.Fatalf("%s: %s %s", args[0], out.String(), stderr.String())
		}
	}
	for _, tc := range []struct {
		args []string
		want string
		code int
	}{
		{nil, "中😀\r\n\x00local", 0},
		{[]string{"invalid"}, "expected UTF-8 text\n", 1},
	} {
		cmd := exec.Command(exe, tc.args...)
		var out, stderr bytes.Buffer
		cmd.Stdout, cmd.Stderr = &out, &stderr
		err := cmd.Run()
		if cmd.ProcessState == nil || cmd.ProcessState.ExitCode() != tc.code || out.String() != tc.want || stderr.String() != "warning\r\n" {
			t.Fatalf("%v: output %q, diagnostic %q", err, out.String(), stderr.String())
		}
	}
	// An unwritable destination must enter the err branch, even for valid text.
	file, err := os.Open(entry)
	if err != nil {
		t.Fatal(err)
	}
	defer file.Close()
	cmd := exec.Command(exe)
	cmd.Stdout = file
	if err := cmd.Run(); cmd.ProcessState == nil || cmd.ProcessState.ExitCode() != 6 {
		t.Fatalf("write to read-only output: %v", err)
	}
}

func TestOutputDiagnostics(t *testing.T) {
	for _, tc := range []struct{ src, code string }{
		{`main()=>{let x=io.write_stdout()}`, "E022"},
		{`main()=>{let x=io.write_stderr("x","y")}`, "E022"},
		{`main()=>{let x=io.write_stdout(1)}`, "E014"},
		{`main()=>{let x=io.write_stderr(none)}`, "E014"},
		{`main()=>{let x=io.unknown("x")}`, "E083"},
		{`main()=>{let x=write_stdout("x")}`, "E021"},
		{`bad():result[int,string]=>io.write_stdout("") main()=>{}`, "E075"},
		{`app 80 {GET "/" => {let x=io.write_stderr("x") ret 200 {}}}`, "E044"},
	} {
		entry := moduleFile(t, t.TempDir(), "main.gr", `import io "std/io" `+tc.src)
		var out bytes.Buffer
		if run([]string{"check", entry}, &out, &out) != 1 || !strings.HasPrefix(out.String(), "["+tc.code+"]") {
			t.Errorf("%s: expected %s, got %s", tc.src, tc.code, out.String())
		}
	}
	dir := t.TempDir()
	lib := moduleFile(t, dir, "lib.gr", `import io "std/io"
pub send(s)=>io.write_stdout(s)`)
	entry := moduleFile(t, dir, "main.gr", `import lib "lib.gr" app 80 {GET "/" => {ret 200 {}}}`)
	var out bytes.Buffer
	if run([]string{"check", entry}, &out, &out) != 1 || !strings.Contains(out.String(), "[E044] "+lib+":2:") {
		t.Fatal(out.String())
	}
}
