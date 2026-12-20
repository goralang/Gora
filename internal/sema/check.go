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

type recordType struct {
	ast.Type
	kinds map[string]string
}

type program struct {
	app           *ast.App
	pages         []*ast.Expr
	views         map[string]*ast.Expr
	templates     map[*ast.Expr]*pageTemplate
	types         map[string]recordType
	functions     map[string]ast.Function
	globals       map[string]binding
	budget, steps int
}

type scope struct {
	route  *ast.Route
	worker bool
	*program
	local    map[string]binding
	parent   *scope
	checking bool // validate both paths with type placeholders instead of computing values
	calls    int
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
		types:     make(map[string]recordType),
		functions: make(map[string]ast.Function),
		globals:   make(map[string]binding),
		budget:    16 << 20,
		steps:     1000000,
	}
	files := viewLoader{dir: dir, remaining: 16 << 20, byPath: make(map[string]*viewSource)}
	if err := p.resolveViews(&files); err != nil {
		return nil, err
	}
	for _, typ := range app.Types {
		if _, exists := p.types[typ.Name]; exists || builtin(typ.Name) {
			return nil, problem("E012", typ.Offset, typ.Name)
		}
		kinds := make(map[string]string, len(typ.Fields))
		for _, field := range typ.Fields {
			if field.Kind != "" && fieldPlaceholder(field.Kind) == nil {
				return nil, problem("E070", field.KindOffset, field.Kind)
			}
			kinds[field.Name] = field.Kind
		}
		p.types[typ.Name] = recordType{Type: typ, kinds: kinds}
	}
	for _, fn := range app.Functions {
		if _, exists := p.types[fn.Name]; exists || builtin(fn.Name) {
			return nil, problem("E012", fn.Offset, fn.Name)
		}
		if app.Port == nil && fn.Name == "main" && len(fn.Params) != 0 {
			return nil, problem("E043", fn.Offset, "")
		}
		if _, ok := p.functions[fn.Name]; ok {
			return nil, problem("E012", fn.Offset, fn.Name)
		}
		p.functions[fn.Name] = fn
	}
	// Validate function bodies before executing any initializer that might call them.
	file := scope{program: p, local: p.globals, checking: true}
	for _, stmt := range app.Globals {
		if err := file.assign(stmt); err != nil {
			return nil, err
		}
	}
	for _, fn := range app.Functions {
		frame := p.frame(true)
		for _, name := range fn.Params {
			frame.local[name] = binding{}
		}
		if app.Port == nil && fn.Name == "main" {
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
	return scope{program: p, local: map[string]binding{}, checking: checking}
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
			if _, global := s.globals[name]; global {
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
		case string:
			// A mutable string used as a field key may change after this point.
			v = ""
		case value.Record:
			// Only annotated fields have a stable type after reassignment.
			// A binding may share the initializer with another variable.
			rec.Fields = make(map[string]any, len(rec.Fields))
			for name, kind := range s.types[rec.Name].kinds {
				rec.Fields[name] = fieldPlaceholder(kind)
			}
			v = rec
		case map[string]any:
			v = map[string]any(nil)
		case result:
			v = result{}
		}
	}
	if !s.checking || stmt.Declare {
		b.value = v
		vars[name] = b
	}
	return nil
}
