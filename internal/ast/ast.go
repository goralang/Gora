// Package ast describes a service with constant JSON responses.
package ast

type App struct {
	Port   int
	Routes []Route
}

type Route struct {
	Path   string
	Status int
	Body   map[string]string
}
