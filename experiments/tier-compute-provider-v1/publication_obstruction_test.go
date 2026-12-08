// Original public-safe deterministic filesystem obstruction diagnostic.
package provider

import (
 "bytes"
 "crypto/sha256"
 "encoding/hex"
 "os"
 "path/filepath"
 "testing"

 tm "github.com/SemperSupra/oneirifact/experiments/tier-matrix"
)

func poHash(b []byte) string { h := sha256.Sum256(b); return hex.EncodeToString(h[:]) }

func poFile(t *testing.T, l *tm.LocalLedger, data []byte) {
 t.Helper()
 got, err := l.ReadObject(poHash(data))
 if err != nil || !bytes.Equal(got, data) { t.Fatalf("object %s: %v", poHash(data), err) }
}

func poObstruct(t *testing.T, path string) {
 t.Helper()
 if err := os.Mkdir(path, 0700); err != nil { t.Fatal(err) }
}

func poRemove(t *testing.T, path string) {
 t.Helper()
 if err := os.Remove(path); err != nil { t.Fatal(err) }
}

func poObjects(t *testing.T, root string) (int, int64) {
 t.Helper()
 entries, err := os.ReadDir(filepath.Join(root,"objects"))
 if err != nil { t.Fatal(err) }
 var size int64
 for _, e := range entries {
  info, err := e.Info()
  if err != nil { t.Fatal(err) }
  if !info.Mode().IsRegular() || len(e.Name()) != 64 { t.Fatalf("unexpected object %s",e.Name()) }
  size += info.Size()
 }
 return len(entries),size
}

func TestPublicationObstruction(t *testing.T) {
 root := t.TempDir()
 l, err := tm.OpenLocalLedger(root)
 if err != nil { t.Fatal(err) }
 source := []byte("[2,4,8]")
 output := []byte("14")
 candidates := []tm.Candidate{{ID:"local-sum",Tier:tm.StudioFull,Location:"local",Qualified:true,Probed:true,Operations:[]string{"sum"},CapacityUnits:64}}
 request := tm.Request{ID:"job",Operation:"sum",SourceSHA256:poHash(source),Units:3,Entitled:true,Rights:true,LocalOnly:true}
 // Actual directory obstruction at the content-addressed pathname.
 object := filepath.Join(root,"objects",poHash(source))
 poObstruct(t,object)
 if _,err = l.Submit(request,candidates,source); err == nil || err.Error() != "INVALID_OBJECT_FILE" { t.Fatalf("object obstruction: %v",err) }
 if l.Revision()!=0 { t.Fatal("object failure advanced revision") }
 if _,ok:=l.Get("job");ok {t.Fatal("object failure admitted job")}
 poRemove(t,object)
 n,b:=poObjects(t,root)
 if n!=0 || b!=0 {t.Fatal("object failure left a regular object")}
 t.Log("OBJECT_OBSTRUCTION_PASS revision=0 regular_objects=0")

 // Obstruct the next snapshot, not the source object.
 snap1:=filepath.Join(root,"snapshot-0000000000000001.json")
 poObstruct(t,snap1)
 if _,err=l.Submit(request,candidates,source);err==nil||err.Error()!="SNAPSHOT_ALREADY_EXISTS"{t.Fatalf("submit obstruction: %v",err)}
 if l.Revision()!=0 {t.Fatal("failed submit advanced revision")}
 if _,ok:=l.Get("job");ok{t.Fatal("failed submit admitted job")}
 if _,err=tm.OpenLocalLedger(root);err==nil||err.Error()!="NONREGULAR_SNAPSHOT"{t.Fatalf("obstructed reopen: %v",err)}
 n,b=poObjects(t,root)
 if n!=1||b!=int64(len(source)){t.Fatalf("unexpected submit custody %d/%d",n,b)}
 poFile(t,l,source)
 t.Logf("SUBMIT_CUSTODY_RED unreferenced_objects=%d bytes=%d revision=0",n,b)
 poRemove(t,snap1)
 l,err=tm.OpenLocalLedger(root);if err!=nil||l.Revision()!=0{t.Fatalf("repair reopen: %v",err)}
 job,err:=l.Submit(request,candidates,source)
 if err!=nil||job.State!=tm.JobQueued||l.Revision()!=1{t.Fatalf("recovered submit: %+v %v",job,err)}
 n,b=poObjects(t,root)
 if n!=1||b!=int64(len(source)){t.Fatal("recovered submit duplicated object")}
 job,err=l.Claim("job",10,50)
 if err!=nil||job.LeaseEpoch!=1||l.Revision()!=2{t.Fatalf("claim: %+v %v",job,err)}
 // Obstruct completion publication after valid lease admission.
 snap3:=filepath.Join(root,"snapshot-0000000000000003.json")
 poObstruct(t,snap3)
 if _,err=l.Complete("job",1,11,output);err==nil||err.Error()!="SNAPSHOT_ALREADY_EXISTS"{t.Fatalf("complete obstruction: %v",err)}
 current,ok:=l.Get("job")
 if !ok||current.State!=tm.JobRunning||current.OutputSHA256!=""||l.Revision()!=2{t.Fatal("failed complete changed authority")}
 n,b=poObjects(t,root)
 if n!=2||b!=int64(len(source)+len(output)){t.Fatalf("unexpected completion custody %d/%d",n,b)}
 poFile(t,l,output)
 t.Logf("COMPLETE_CUSTODY_RED unreferenced_objects=1 bytes=%d revision=2",len(output))
 if _,err=tm.OpenLocalLedger(root);err==nil||err.Error()!="NONREGULAR_SNAPSHOT"{t.Fatalf("obstructed completion reopen: %v",err)}
 poRemove(t,snap3)
 l,err=tm.OpenLocalLedger(root);if err!=nil||l.Revision()!=2{t.Fatalf("complete repair reopen: %v",err)}
 job,err=l.Complete("job",1,11,output)
 if err!=nil||job.State!=tm.JobComplete||job.OutputSHA256!=poHash(output)||l.Revision()!=3{t.Fatalf("recovered complete: %+v %v",job,err)}
 l,err=tm.OpenLocalLedger(root);if err!=nil||l.Revision()!=3{t.Fatalf("final reopen: %v",err)}
 poFile(t,l,source);poFile(t,l,output)
 job,err=l.Complete("job",1,11,output)
 if err!=nil||job.State!=tm.JobComplete||l.Revision()!=3{t.Fatalf("idempotent completion: %+v %v",job,err)}
 n,b=poObjects(t,root)
 if n!=2||b!=int64(len(source)+len(output)){t.Fatal("recovered completion duplicated object")}
 t.Logf("AUTHORITY_RECOVERY_PASS revision=3 objects=%d bytes=%d source=%s output=%s",n,b,poHash(source),poHash(output))
}
