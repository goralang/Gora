// Package sema resolves names and evaluates request-independent routes.
package sema

import (
	"reflect"

	"github.com/goralang/Gora/internal/ast"
	"github.com/goralang/Gora/internal/diag"
	"github.com/goralang/Gora/internal/value"
)

type requestFields map[string]bool

// Service keeps validated syntax for runtime generation and precomputed static responses.
type Service struct {
	Source    *ast.App
	Port      int
	Routes    []Route
	Statics   []Mount
	viewFiles []viewFile
	Pages     []RuntimePage // validated templates needed by runtime routes
}
type Route struct {
	Path   string
	Status int
	Body   map[string]any
	HTML   *string // nil for JSON; an empty HTML body is valid
}

type binding struct {
	value   any
	mutable bool
	worker  bool
}

type program struct {
	app           *ast.App
	pages         []*ast.Expr
	views         map[string]*ast.Expr
	templates     map[*ast.Expr]*pageTemplate
	types         map[string]*recordType
	modules       map[*ast.Module]*namespace
	globals       map[string]binding
	budget, steps int
}

type namespace struct {
	module    *ast.Module
	imports   map[string]*ast.Module
	functions map[string]ast.Function
	records   map[string]*recordType
}

type scope struct {
	*namespace
	returns *ast.ResultType
	route   *ast.Route
	worker  bool
	*program
	local        map[string]binding
	parent       *scope
	checking     bool // validate both paths with type placeholders instead of computing values
	calls        int
	literalDepth int // consecutive array literals, including in deferred code
}

func problem(code string, offset int, arg string) error {
	return &diag.Error{Code: code, Offset: offset, Arg: arg}
}

func Check(app *ast.App) (*Service, error) { return CheckDir(app, ".") }

// CheckDir resolves external views and static assets relative to the directory containing the .gr file.
func CheckDir(app *ast.App, dir string) (*Service, error) {
	p := &program{
		app:       app,
		views:     make(map[string]*ast.Expr, len(app.Views)),
		templates: make(map[*ast.Expr]*pageTemplate),
		types:     make(map[string]*recordType),
		modules:   make(map[*ast.Module]*namespace),
		globals:   make(map[string]binding),
		budget:    16 << 20,
		steps:     1000000,
	}
	files := viewLoader{dir: dir, remaining: 16 << 20, byPath: make(map[string]*viewSource)}
	if err := p.resolveViews(&files); err != nil {
		return nil, err
	}
	modules := app.Modules()
	for _, m := range modules {
		if err := p.declare(m); err != nil {
			return nil, err
		}
	}
	// Validate function bodies before executing any initializer that might call them.
	file := p.frame(true)
	file.local = p.globals
	for _, stmt := range app.Globals {
		if err := file.assign(stmt); err != nil {
			return nil, err
		}
	}
	for _, m := range modules {
		for _, fn := range m.Functions {
			frame := p.frame(true)
			frame.namespace = p.modules[m]
			frame.returns = fn.Signature
			for _, name := range fn.Params {
				frame.local[name] = binding{}
			}
			if app.Port == nil && fn.Name == "main" && fn.Signature == nil {
				out, err := frame.execute(fn.Body)
				app.MainFallsThrough = out == nil
				if err != nil {
					return nil, err
				}
				continue
			}
			if err := frame.validate(fn.Body); err != nil {
				return nil, err
			}
		}
	}
	if app.Port == nil {
		return &Service{Source: app}, nil
	}
	clear(p.globals)
	file.checking = false
	for _, stmt := range app.Globals {
		if err := file.assign(stmt); err != nil {
			return nil, err
		}
	}
	v, err := file.eval(app.Port, 0)
	if err != nil {
		return nil, err
	}
	port, ok := v.(int64)
	if !ok || port < 1 || port > 65535 {
		return nil, problem("E006", app.Port.Offset, "")
	}
	service := &Service{Port: int(port), Source: app, viewFiles: files.inputs}
	// A later print or file operation defers every route to runtime.
	// Validate all routes before deciding which ones to fold.
	pages := make([][]*ast.Expr, len(app.Routes))
	for i := range app.Routes {
		route := &app.Routes[i]
		p.pages = nil
		handler := p.frame(true)
		handler.route = route
		if route.Request != "" {
			fields := requestFields{"json": true}
			for _, name := range route.Params {
				fields[name] = true
			}
			handler.local[route.Request] = binding{value: fields}
		}
		if err := handler.validate(route.Body); err != nil {
			return nil, err
		}
		pages[i] = p.pages
	}
	// Emit each dynamic template once, in first-use order. A static route
	// using the same declaration must not suppress the runtime template.
	emitted := make(map[*ast.Expr]bool)
	for i := range app.Routes {
		route := &app.Routes[i]
		if app.Runtime || route.Request != "" || route.Concurrent {
			for _, literal := range pages[i] {
				if !emitted[literal] {
					service.Pages = append(service.Pages, p.templates[literal].RuntimePage)
					emitted[literal] = true
				}
			}
			service.Routes = append(service.Routes, Route{Path: route.Path})
			continue
		}
		result, err := p.frame(false).execute(route.Body)
		if err != nil {
			return nil, err
		}
		r := result.(Route)
		r.Path = route.Path
		service.Routes = append(service.Routes, r)
	}
	service.Statics, err = loadAssets(dir, app.Statics, files.inputs)
	return service, err
}

func (p *program) frame(checking bool) scope {
	return scope{namespace: p.modules[&p.app.Module], program: p, local: map[string]binding{}, checking: checking}
}

func (s scope) lookup(name string) map[string]binding {
	for current := &s; current != nil; current = current.parent {
		if _, ok := current.local[name]; ok {
			return current.local
		}
	}
	return nil
}

func (s scope) assign(stmt ast.Statement) error {
	name := stmt.Name
	vars := s.local
	b, exists := vars[name]
	if stmt.Declare {
		if exists {
			return problem("E012", stmt.Offset, name)
		}
		b.mutable = stmt.Mutable
		b.worker = s.worker
	} else {
		vars = s.lookup(name)
		if vars == nil {
			if _, global := s.globals[name]; global && s.module.ID == 0 {
				return problem("E017", stmt.Offset, name)
			}
			return problem("E011", stmt.Offset, name)
		}
		b = vars[name]
		if s.worker && !b.worker && b.mutable {
			return problem("E037", stmt.Offset, name)
		}
		if !b.mutable {
			return problem("E013", stmt.Offset, name)
		}
	}
	if stmt.Index != nil || stmt.Append {
		var key any = value.AppendIndex{}
		at := stmt.Offset
		if stmt.Index != nil {
			var err error
			key, err = s.eval(stmt.Index, 0)
			if err != nil {
				return err
			}
			at = stmt.Index.Offset
		}
		item, err := s.eval(stmt.Value, 0)
		if err != nil {
			return err
		}
		out, cost, code := value.SetIndex(b.value, key, item, s.checking, s.budget)
		if code != "" {
			if !value.IsElement(item) {
				at = stmt.Value.Offset
			}
			return problem(code, at, "[]")
		}
		if !s.checking {
			s.budget -= cost
			b.value = out
			vars[name] = b
		}
		return nil
	}
	v, err := s.eval(stmt.Value, 0)
	if err != nil {
		return err
	}
	if !stmt.Declare && b.value != nil && v != nil && (reflect.TypeOf(b.value) != reflect.TypeOf(v) || !value.SameKind(b.value, v)) {
		return problem("E014", stmt.Offset, name)
	}
	// Reassignment can change an object's fields or a result's payload.
	// Keep the outer type during validation and resolve the contents on execution.
	if s.checking && stmt.Mutable {
		switch rec := v.(type) {
		case []any:
			// Replacement or append can change the element types.
			v = []any{}
		case string:
			// A mutable string used as a field key may change after this point.
			v = ""
		case value.Record:
			v = s.types[rec.Name].shape
		case map[string]any:
			v = map[string]any(nil)
		case result:
			v = result{dynamic: true}
		}
	}
	if !s.checking || stmt.Declare {
		b.value = value.Snapshot(v)
		vars[name] = b
	}
	return nil
}

func (p *program) declare(m *ast.Module) error {
	n := &namespace{
		module: m, imports: make(map[string]*ast.Module),
		functions: make(map[string]ast.Function), records: make(map[string]*recordType),
	}
	p.modules[m] = n
	for _, imp := range m.Imports {
		if imp.Target == nil {
			return problem("E084", imp.PathOffset, imp.Path)
		}
		n.imports[imp.Alias] = imp.Target
	}
	if err := p.resolveTypes(n); err != nil {
		return err
	}
	if m.ID == 0 {
		for _, stmt := range p.app.Globals {
			if n.imports[stmt.Name] != nil {
				return problem("E012", stmt.Offset, stmt.Name)
			}
		}
		for _, v := range p.app.Views {
			if n.imports[v.Name.Text] != nil {
				return problem("E012", v.Name.Offset, v.Name.Text)
			}
		}
	}
	for i := range m.Functions {
		fn := &m.Functions[i]
		if n.records[fn.Name] != nil || reservedBuiltin(fn.Name) || n.imports[fn.Name] != nil {
			return problem("E012", fn.Offset, fn.Name)
		}
		if p.app.Port == nil && fn.Name == "main" && len(fn.Params) != 0 {
			return problem("E043", fn.Offset, "")
		}
		if _, ok := n.functions[fn.Name]; ok {
			return problem("E012", fn.Offset, fn.Name)
		}
		if err := p.signature(n, fn); err != nil {
			return err
		}
		n.functions[fn.Name] = *fn
	}
	return nil
}
