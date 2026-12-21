// Package ir defines Gora's structured, target-independent intermediate form.
// It owns all program data. No syntax nodes, source files or code generators
// are required to traverse a Program.
package ir

const Version = 1

type Program struct {
	Version int
	Modules []Module
	Globals Block    `json:",omitempty"`
	Port    int      `json:",omitempty"` // zero selects the CLI entry
	PortAt  int      `json:",omitempty"`
	Routes  []Route  `json:",omitempty"`
	Pages   []Page   `json:",omitempty"`
	Statics []Mount  `json:",omitempty"`
	Origins []string `json:",omitempty"`
}

type Module struct {
	ID        int
	Path      string
	Records   []Record   `json:",omitempty"`
	Functions []Function `json:",omitempty"`
}

type Record struct {
	Name, Identity string
	Fields         []Field
}

type Field struct {
	Name string
	Kind string `json:",omitempty"` // empty means dynamically checked
}

type Signature struct{ OK, Err string }

type Function struct {
	Name   string
	At     int
	Params []Slot     `json:",omitempty"`
	Result *Signature `json:",omitempty"`
	Body   Block
}

type Route struct {
	Pattern    string
	Request    Slot      `json:",omitempty"`
	Concurrent bool      `json:",omitempty"`
	Constant   *Response `json:",omitempty"`
	Body       Block     `json:",omitempty"`
}

type Response struct {
	Status     int
	MIME, Body string
}

type Page struct {
	Pattern string
	Fields  []Rule `json:",omitempty"`
}

type Rule struct {
	Name    string
	Boolean bool
	Weight  int
}

type Mount struct {
	Pattern string
	Files   []Asset
}
type Asset struct {
	Name string
	Data []byte
}

// Slots identify bindings, including shadowed names. Zero means absent.
type Slot int
type Block []Stmt

// Args are evaluated once, left to right. Match always puts the success
// arm in Body (Slot) and the error arm in Else (Alt).
type Stmt struct {
	Op     string
	At     int
	Slot   Slot   `json:",omitempty"`
	Alt    Slot   `json:",omitempty"`
	Args   []Expr `json:",omitempty"`
	Body   Block  `json:",omitempty"`
	Else   Block  `json:",omitempty"`
	Status int    `json:",omitempty"`
	Page   int    `json:",omitempty"` // one-based index for render
}

// Expr is a postfix program with one result. Each step consumes its last
// N operands in source order and pushes one Gora value. At is the byte
// offset in the loader's source space. Text holds decoded data, an operator,
// a canonical intrinsic or the local part of a resolved symbol.
type Expr []Step
type Step struct {
	Op     string
	At     int
	N      int     `json:",omitempty"`
	Text   string  `json:",omitempty"`
	Slot   Slot    `json:",omitempty"`
	Module int     `json:",omitempty"`
	Fields []Field `json:",omitempty"` // source order, including positional constructors
}

// Fold visits a verified expression in evaluation order. Operands are
// borrowed for the duration of apply. T can also be a backend value ID.
func Fold[T any](e Expr, apply func(Step, []T) T) T {
	var stack []T
	for _, step := range e {
		i := len(stack) - step.N
		result := apply(step, stack[i:])
		stack = append(stack[:i], result)
	}
	return stack[0]
}

// Bounds distinguishes omitted slice bounds from explicit values.
func Bounds[T any](s Step, args []T, missing T) (T, T) {
	lo, hi := missing, missing
	if s.Op == "index" || s.Text == "lo" || s.Text == "both" {
		lo = args[1]
	}
	if s.Text == "hi" || s.Text == "both" {
		hi = args[len(args)-1]
	}
	return lo, hi
}

// Walk visits operations before their consuming statement, then both child
// blocks. It also visits deferred bodies that may never execute. A backend
// can use this for capability checks without allocating target code.
func (p *Program) Walk(step func(Step) error, stmt func(Stmt) error) error {
	var block func(Block) error
	block = func(body Block) error {
		for _, s := range body {
			for _, arg := range s.Args {
				for _, op := range arg {
					if err := step(op); err != nil {
						return err
					}
				}
			}
			if err := stmt(s); err != nil {
				return err
			}
			if err := block(s.Body); err != nil {
				return err
			}
			if err := block(s.Else); err != nil {
				return err
			}
		}
		return nil
	}
	if err := block(p.Globals); err != nil {
		return err
	}
	for _, m := range p.Modules {
		for _, fn := range m.Functions {
			if err := block(fn.Body); err != nil {
				return err
			}
		}
	}
	for _, r := range p.Routes {
		if err := block(r.Body); err != nil {
			return err
		}
	}
	return nil
}
