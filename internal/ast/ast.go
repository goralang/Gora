// Package ast describes a parsed Gora service before name resolution.
package ast

type App struct {
	Functions []Function
	Globals   []Statement
	Port      *Expr
	Routes    []Route
}

type Route struct {
	Path string
	Body Block
}

type Function struct {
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

type Return struct {
	Value  *Expr // function result
	Status int   // HTTP response
	Fields []Field
}

type Field struct {
	Key   string
	Value *Expr
}

// A statement with neither Branch nor Return is a binding or assignment.
type Statement struct {
	Branch           *Branch
	Return           *Return
	Offset           int
	Name             string
	Declare, Mutable bool
	Value            *Expr
}

// Expr is a literal or name (no children), unary operator (right child),
// or binary operator. Offset points at the token, including for operators.
type Expr struct {
	Args        []*Expr // non-nil for calls, including zero arguments
	Text        string
	Offset      int
	Left, Right *Expr
}
