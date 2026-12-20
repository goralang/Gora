// Command verify checks two JSON lines from the Gora frontend against a
// single source file. It is built on the test host, never shipped with gorac.
package main

import (
	"bytes"
	"fmt"
	"io"
	"log"
	"os"

	"github.com/goralang/Gora/internal/frontendtest"
	"github.com/goralang/Gora/internal/lexer"
	"github.com/goralang/Gora/internal/parser"
)

func main() {
	log.SetFlags(0)
	if len(os.Args) != 3 || (os.Args[1] != "entry" && os.Args[1] != "library") {
		log.Fatal("usage: verify (entry | library) FILE.gr")
	}
	src, err := os.ReadFile(os.Args[2])
	if err != nil {
		log.Fatal(err)
	}
	tokens, err := lexer.Scan(string(src))
	if err != nil {
		log.Fatal(err)
	}
	var root any
	if os.Args[1] == "library" {
		root, err = parser.ParseLibrary(string(src), 0)
	} else {
		root, err = parser.Parse(string(src))
	}
	if err != nil {
		log.Fatal(err)
	}
	data, err := io.ReadAll(os.Stdin)
	if err != nil {
		log.Fatal(err)
	}
	split := bytes.IndexByte(data, '\n') + 1
	if err := frontendtest.CheckTokens(tokens, data[:split]); err != nil {
		log.Fatal(err)
	}
	nodes, err := frontendtest.CheckAST(root, data[split:])
	if err != nil {
		log.Fatal(err)
	}
	fmt.Println(len(tokens), nodes)
}
