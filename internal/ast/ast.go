// Package ast describes a parsed Gora service before name resolution.
package ast

type Type struct {
	Name   string
	Offset int
	Fields []TypeField
}

type TypeField struct {
	Name       string
	Offset     int
	Kind       string // empty for an unannotated field
	KindOffset int
}

type App struct {
	MainFallsThrough bool
	Types            []Type
	Views            []View
	Runtime          bool // program uses operations deferred until execution
	Functions        []Function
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
	Result *ResultType
	Name   string
	Offset int
	Params []string
	Body   Block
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
	Value            *Expr
}

// Expr stores the offset of its token. A selector uses Left and Member.
type Expr struct {
	PureBuiltin bool // resolved by sema after collecting functions and types
	Slice       bool
	End         *Expr
	Elements    []*Expr // non-nil for arrays
	Index       *Expr   // subscript on Left
	Fields      []Field // non-nil for objects, including {}
	Member      string
	Args        []*Expr // non-nil for calls, including zero arguments
	Text        string
	Offset      int
	Left, Right *Expr
}
