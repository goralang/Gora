// Package ast describes a parsed Gora service before name resolution.
package ast

type App struct {
	Globals []Statement
	Port    *Expr
	Routes  []Route
}

type Route struct {
	Path       string
	Statements []Statement
	Status     int
	Fields     []Field
}

type Field struct {
	Key   string
	Value *Expr
}

type Statement struct {
	Offset           int
	Name             string
	Declare, Mutable bool
	Value            *Expr
}

// Expr is a literal or name (no children), unary operator (right child),
// or binary operator. Offset points at the token, including for operators.
type Expr struct {
	Text        string
	Offset      int
	Left, Right *Expr
}
