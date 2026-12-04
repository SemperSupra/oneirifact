package main

import "testing"

func TestEditor(t *testing.T) {
	e := Editor{Source{0, 20}}
	original := e.Source.Bytes()
	p, err := e.Move(0, 100, false)
	if err != nil || p.X != 100 || e.Source.Bytes() != original {
		t.Fatal("preview mutated source")
	}
	c, err := e.Move(0, 100, true)
	if err != nil || c != p || e.Source != p {
		t.Fatal("commit mismatch")
	}
	before := e.Source.Bytes()
	if _, err = e.Move(0, 50, true); err == nil || e.Source.Bytes() != before {
		t.Fatal("stale commit accepted")
	}
	if _, err = e.Move(1, 181, true); err == nil || e.Source.Bytes() != before {
		t.Fatal("out of bounds accepted")
	}
	var other Editor
	if err = other.Open(before); err != nil || other.Source.Digest() != e.Source.Digest() {
		t.Fatal("reopen mismatch")
	}
	for _, raw := range []string{`{"revision":1,"x":100,"extra":0}`, `{"revision":1,"x":100,"x":100}`, `{"revision":1,"x":181}`, `{}`} {
		if other.Open(raw) == nil || other.Source.Bytes() != before {
			t.Fatal("bad snapshot accepted", raw)
		}
	}
}
