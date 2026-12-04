// Original two-solid revision witness, not the product graph.
package main
import("crypto/sha256";"encoding/hex";"encoding/json";"io";"os")
type Box struct { ID string `json:"id"`; X int `json:"x"`; Y int `json:"y"`; Z int `json:"z"` }
type Source struct { Revision int `json:"revision"`; Objects []Box `json:"objects"` }
type Request struct { Op string `json:"op"`; Source *Source `json:"source,omitempty"`; Expected int `json:"expected,omitempty"`; Digest string `json:"digest,omitempty"`; ID string `json:"id,omitempty"`; Delta int `json:"delta,omitempty"`; Proposal string `json:"proposal,omitempty"` }
type Result struct { OK bool `json:"ok"`; Error string `json:"error,omitempty"`; Source *Source `json:"source,omitempty"`; Digest string `json:"digest,omitempty"` }
func valid(s *Source) bool {
 if s==nil || s.Revision<0 || s.Revision>10000 || len(s.Objects)!=2 {return false}
 if s.Objects[0].ID!="left" || s.Objects[1].ID!="right" {return false}
 for _,b:=range s.Objects {if b.X < -8 || b.X>8 || b.Y!=0 || b.Z!=0 {return false}}
 return true
}
func digest(s *Source) string { b,_:=json.Marshal(s); h:=sha256.Sum256(b); return hex.EncodeToString(h[:]) }
func good(s *Source) Result {return Result{OK:true,Source:s,Digest:digest(s)}}
func bad(s string) Result {return Result{Error:s}}
func initial() *Source {return &Source{Objects:[]Box{{ID:"left",X:-3},{ID:"right",X:3}}}}
func handle(r Request) Result {
 if r.Op=="initial" {return good(initial())}
 if !valid(r.Source) {return bad("invalid source")}
 if r.Op=="inspect" {return good(r.Source)}
 if r.Op!="preview" && r.Op!="commit" {return bad("unknown operation")}
 if r.Expected != r.Source.Revision {return bad("stale revision")}
 if r.Digest!=digest(r.Source) {return bad("source digest mismatch")}
 if r.Delta==0 || r.Delta < -4 || r.Delta>4 {return bad("invalid delta")}
 next:=&Source{Revision:r.Source.Revision,Objects:append([]Box(nil),r.Source.Objects...)}
 found:=false
 for i:=range next.Objects {if next.Objects[i].ID==r.ID {next.Objects[i].X+=r.Delta;found=true}}
 if !found || !valid(next) {return bad("invalid target or bounds")}
 if r.Op=="preview" {return good(next)}
 if r.Proposal!=digest(next) {return bad("proposal digest mismatch")}
 next.Revision++
 if !valid(next) {return bad("revision exhausted")}
 return good(next)
}
func main() {
 d:=json.NewDecoder(io.LimitReader(os.Stdin,65537));d.DisallowUnknownFields()
 var r Request;var extra interface{}
 if d.Decode(&r)!=nil || d.Decode(&extra)!=io.EOF {_=json.NewEncoder(os.Stdout).Encode(bad("invalid request"));return}
 _=json.NewEncoder(os.Stdout).Encode(handle(r))
}
