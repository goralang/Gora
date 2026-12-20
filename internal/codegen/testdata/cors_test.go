package main

import (
	"net/http/httptest"
	"testing"
)

func TestMultipleOrigins(t *testing.T) {
	mux := routes()
	for _, origin := range []string{"https://app.example.com", "http://localhost:8000"} {
		r := httptest.NewRequest("GET", "/", nil)
		r.Header.Set("Origin", origin)
		w := httptest.NewRecorder()
		mux.ServeHTTP(w, r)
		if w.Code != 200 || w.Header().Get("Access-Control-Allow-Origin") != origin {
			t.Errorf("origin %q: %v", origin, w)
		}
	}
}
