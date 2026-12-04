package main
import "testing"
func TestRevisionAndProposal(t *testing.T) {
 s:=initial();before:=digest(s)
 r:=Request{Op:"preview",Source:s,Expected:0,Digest:before,ID:"left",Delta:2}
 pre:=handle(r)
 if !pre.OK || pre.Source.Objects[0].X != -1 || digest(s)!=before || pre.Source.Revision!=0 {t.Fatal("preview not isolated")}
 r.Op="commit";r.Proposal=pre.Digest;out:=handle(r)
 if !out.OK || out.Source.Revision!=1 || out.Source.Objects[1].X!=3 || digest(s)!=before {t.Fatal("commit mismatch")}
 r.Source=out.Source;r.Digest=out.Digest;r.Op="preview"
 if handle(r).OK {t.Fatal("stale revision accepted")}
 r.Expected=1;r.Digest="wrong";if handle(r).OK {t.Fatal("wrong source accepted")}
 r.Digest=out.Digest;r.Op="commit";r.Proposal="wrong";if handle(r).OK {t.Fatal("wrong proposal accepted")}
 r.Op="preview";r.ID="missing";if handle(r).OK {t.Fatal("unknown target accepted")}
 r.ID="left";r.Delta=99;if handle(r).OK {t.Fatal("invalid delta accepted")}
}
