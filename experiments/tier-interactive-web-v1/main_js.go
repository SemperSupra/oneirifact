package main

import (
	"encoding/json"
	"syscall/js"
)

func main() {
	e := Editor{Source{0, 20}}
	f := js.FuncOf(func(_ js.Value, args []js.Value) any {
		var req struct {
			Op          string
			Expected, X int
			Raw         string
		}
		var err error
		var p *Source
		if len(args) != 1 || json.Unmarshal([]byte(args[0].String()), &req) != nil {
			return `{"error":"invalid request"}`
		}
		switch req.Op {
		case "read":
		case "preview", "commit":
			var s Source
			s, err = e.Move(req.Expected, req.X, req.Op == "commit")
			if err == nil {
				p = &s
			}
		case "open":
			err = e.Open(req.Raw)
		default:
			return `{"error":"unknown operation"}`
		}
		out := struct {
			Raw     string  `json:"raw"`
			Digest  string  `json:"digest"`
			Preview *Source `json:"preview,omitempty"`
			Error   string  `json:"error,omitempty"`
		}{e.Source.Bytes(), e.Source.Digest(), p, ""}
		if err != nil {
			out.Error = err.Error()
		}
		b, _ := json.Marshal(out)
		return string(b)
	})
	js.Global().Set("fixtureEdit", f)
	select {}
}
