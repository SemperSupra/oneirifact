package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
)

type Source struct {
	Revision int `json:"revision"`
	X        int `json:"x"`
}
type Editor struct{ Source Source }

func (s Source) Bytes() string { b, _ := json.Marshal(s); return string(b) }
func (s Source) Digest() string {
	h := sha256.Sum256([]byte(s.Bytes()))
	return hex.EncodeToString(h[:])
}
func (e *Editor) Move(expected, x int, commit bool) (Source, error) {
	if expected != e.Source.Revision {
		return e.Source, errors.New("stale revision")
	}
	if x < 0 || x > 180 {
		return e.Source, errors.New("out of bounds")
	}
	if e.Source.Revision >= 1000000 {
		return e.Source, errors.New("revision limit")
	}
	next := Source{e.Source.Revision + 1, x}
	if commit {
		e.Source = next
	}
	return next, nil
}
func (e *Editor) Open(raw string) error {
	var s Source
	if len(raw) > 100 || json.Unmarshal([]byte(raw), &s) != nil || s.Bytes() != raw || s.Revision < 0 || s.Revision > 1000000 || s.X < 0 || s.X > 180 {
		return fmt.Errorf("invalid snapshot")
	}
	e.Source = s
	return nil
}
