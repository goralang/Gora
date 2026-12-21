package ir

import (
	"strings"
	"testing"
)

func TestVerify(t *testing.T) {
	val := Expr{{Op: "int", Text: "1"}}
	ret := Stmt{Op: "return", Args: []Expr{val}}
	let := Stmt{Op: "let", Slot: 1, Args: []Expr{val}}
	read := Stmt{Op: "print", Args: []Expr{{{Op: "load", Slot: 1}}}}
	valid := Block{let, read, ret}
	entry := func(body Block) *Program {
		return &Program{Version: Version, Modules: []Module{{Functions: []Function{{Name: "main", Body: body}}}}}
	}
	if err := entry(valid).Verify(); err != nil {
		t.Fatal(err)
	}
	for name, body := range map[string]Block{
		"fallthrough":           {let},
		"unreachable":           {ret, read},
		"unknown statement":     {{Op: "jump"}, ret},
		"duplicate declaration": {let, let, ret},
		"before declaration":    {read, let, ret},
		"self reference":        {{Op: "let", Slot: 1, Args: read.Args}, ret},
		"immutable":             {let, {Op: "set", Slot: 1, Args: []Expr{val}}, ret},
		"branch scope":          {{Op: "if", Args: []Expr{{{Op: "bool", Text: "true"}}}, Body: Block{let}}, read, ret},
		"loop falls through":    {{Op: "loop", Args: []Expr{{{Op: "array"}}}, Slot: 2, Body: Block{ret}}},
		"worker in function":    {{Op: "spawn"}, ret},
		"response in function":  {{Op: "respond", Status: 200, Args: []Expr{val}}},
		"missing argument":      {{Op: "return"}},
	} {
		t.Run(name, func(t *testing.T) {
			if err := entry(body).Verify(); err == nil {
				t.Fatal("accepted invalid block")
			}
		})
	}
	for name, e := range map[string]Expr{
		"unknown operation":       {{Op: "asm"}},
		"stack underflow":         {{Op: "binary", Text: "+", N: 2}},
		"stack residue":           {val[0], val[0]},
		"bad literal":             {{Op: "int", Text: "9223372036854775808"}},
		"wrong call arity":        {val[0], {Op: "call", Text: "main", N: 1}},
		"missing module":          {{Op: "call", Text: "main", Module: 1}},
		"unknown intrinsic":       {{Op: "intrinsic", Text: "sys"}},
		"effect as value":         {{Op: "intrinsic", Text: "print"}},
		"bad slice":               {val[0], {Op: "slice", Text: "hi", N: 1}},
		"untyped result":          {val[0], {Op: "typed_err", N: 1}},
		"channel outside request": {{Op: "chan"}},
		"unknown record":          {{Op: "record", Text: "Undefined"}},
		"duplicate key":           {val[0], val[0], {Op: "object", N: 2, Fields: []Field{{Name: "x"}, {Name: "x"}}}},
	} {
		t.Run(name, func(t *testing.T) {
			if err := entry(Block{{Op: "return", Args: []Expr{e}}}).Verify(); err == nil {
				t.Fatal("accepted invalid expression")
			}
		})
	}
}

func TestWorkerAndPageContract(t *testing.T) {
	decl := Stmt{Op: "let", Slot: 1, Args: []Expr{{{Op: "int", Text: "1"}}}}
	task := Stmt{Op: "spawn", Body: Block{{Op: "print", Args: []Expr{{{Op: "load", Slot: 1}}}}}}
	response := Stmt{Op: "render", Status: 200, Page: 1, Args: []Expr{{{Op: "object"}}}}
	p := Program{Version: Version, Modules: []Module{{}}, Port: 80, Pages: []Page{{Pattern: "hello"}}, Routes: []Route{{Pattern: "GET /", Concurrent: true, Body: Block{decl, task, response}}}}
	if err := p.Verify(); err != nil {
		t.Fatal(err)
	}
	p.Routes[0].Body[0].Op = "var"
	if err := p.Verify(); err == nil || !strings.Contains(err.Error(), "load") {
		t.Fatalf("mutable worker capture: %v", err)
	}
	p.Routes[0].Body[0] = decl
	p.Pages = nil
	if err := p.Verify(); err == nil {
		t.Fatal("accepted missing page")
	}
}
