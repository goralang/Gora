// Package ast describes a parsed Gora service before name resolution.
package ast

import "slices"

type Type struct {
	Public bool
	Name   string
	Offset int
	Fields []TypeField
}

type TypeField struct {
	Name       string
	Offset     int
	Kind       string // empty for an unannotated field
	KindOffset int
	Resolved   string // canonical identity after type checking
}

type Import struct {
	Alias, Path        string
	Offset, PathOffset int
	Target             *Module // resolved by the loader
}

// TypeName is independent of import aliases and the working directory.
// Entry types retain their single-file names.
func (m *Module) TypeName(name string) string {
	if m.Path == "" {
		return name
	}
	return m.Path + "." + name
}

type Module struct {
	Builtins  map[string]string // standard library exports mapped to shared value operations
	Path      string            // normalized path relative to the entry directory
	Types     []Type
	ID        int // 0 for the entry, then dependencies in stable postorder
	Imports   []Import
	Functions []Function
}

// Modules returns each dependency once, before its callers, ending with the entry.
func (a *App) Modules() []*Module {
	return append(slices.Clip(a.Libraries), &a.Module)
}

type App struct {
	Module
	Libraries        []*Module
	MainFallsThrough bool
	Views            []View
	Runtime          bool // program uses operations deferred until execution
	Globals          []Statement
	Port             *Expr
	Routes           []Route
	Statics          []Static
	Origins          []string
}

type View struct {
	Kind   string // view, layout or component
	Name   *Expr
	Layout *Expr // optional layout name on a view
	HTML   *Expr // inline HTML literal
	File   *Expr // alternative path literal, resolved during checking
}

type Static struct {
	Pattern, Directory string
	Offset             int
}

type Route struct {
	Concurrent            bool
	Method, Path, Pattern string
	Request               string
	Params                []string
	Body                  Block
}

type ResultType struct {
	OK, Err             string
	OKOffset, ErrOffset int
}

type Function struct {
	Public    bool
	Result    *ResultType // as written
	Signature *ResultType // resolved types for evaluation and code generation
	Name      string
	Offset    int
	Params    []string
	Body      Block
}

type Block struct {
	Statements []Statement
	End        int // offset of closing brace
}

type Branch struct {
	Condition  *Expr
	Then, Else Block
}

type Match struct {
	Value *Expr
	Arms  [2]Arm // in source order
}

type Arm struct {
	Success bool
	Name    string
	Body    Block
}

type Return struct {
	View   *Expr // optional view name at the call site
	HTML   *Expr // inline literal or resolved declaration; Value holds the fields
	Value  *Expr
	Status int // zero for an ordinary function return
}

type Field struct {
	Offset int // field name
	Key    string
	Value  *Expr
}

// Statements without a control-flow node are bindings or assignments.
type Statement struct {
	Effect           *Expr
	Loop             *Block // Name iterates over Value
	Go               *Block
	Send             *Expr // channel receiving Value
	Close            *Expr
	Match            *Match
	Branch           *Branch
	Return           *Return
	Offset           int
	Name             string
	Declare, Mutable bool
	Index            *Expr // key in name[key] = value
	Append           bool  // name[] = value
	Value            *Expr
}

// Expr stores the offset of its token. A selector uses Left and Member.
type Expr struct {
	Qualifier       string // module alias on a qualified call
	QualifierOffset int
	Target          int    // resolved module ID for calls
	PureBuiltin     string // operation selected by sema, independent of the caller's alias
	Slice           bool
	End             *Expr
	Elements        []*Expr // non-nil for arrays
	Index           *Expr   // subscript on Left
	Fields          []Field // non-nil for objects, including {}
	Member          string
	Args            []*Expr // non-nil for calls, including zero arguments
	Text            string
	Offset          int
	Left, Right     *Expr
}
