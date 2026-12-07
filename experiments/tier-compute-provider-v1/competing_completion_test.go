// Original public-safe diagnostic; not a production multiprocess service.
package provider

import (
 "bytes"
 "context"
 "crypto/sha256"
 "encoding/hex"
 "fmt"
 "os"
 "os/exec"
 "path/filepath"
 "testing"
 "time"

 tm "github.com/SemperSupra/oneirifact/experiments/tier-matrix"
)

func ccDigest(b []byte) string { h:=sha256.Sum256(b); return hex.EncodeToString(h[:]) }
func ccWait(path string, deadline time.Time) error {
 for time.Now().Before(deadline) {
  if _,err:=os.Stat(path);err==nil{return nil}else if !os.IsNotExist(err){return err}
  time.Sleep(10*time.Millisecond)
 }
 return fmt.Errorf("barrier timeout: %s",filepath.Base(path))
}
func ccWrite(t *testing.T,path,value string) {
 t.Helper()
 if err:=os.WriteFile(path,[]byte(value),0600);err!=nil{t.Fatal(err)}
}
func ccRead(t *testing.T,path string) string {
 t.Helper()
 b,err:=os.ReadFile(path);if err!=nil{t.Fatal(err)}
 return string(b)
}
func ccPayload(label string) []byte {return []byte("result-"+label)}
func ccCount(t *testing.T,path string)(int,int64) {
 t.Helper()
 ents,err:=os.ReadDir(filepath.Join(path,"objects"));if err!=nil{t.Fatal(err)}
 var size int64
 for _,e:=range ents {
  i,err:=e.Info();if err!=nil{t.Fatal(err)}
  if !i.Mode().IsRegular()||len(e.Name())!=64{t.Fatalf("unexpected object %s",e.Name())}
  size+=i.Size()
 }
 return len(ents),size
}

func TestCompetingCompletionCustody(t *testing.T) {
 if root:=os.Getenv("TD06_CC_ROOT");root!="" {
  label:=os.Getenv("TD06_CC_LABEL")
  path:=filepath.Join(root,"journal")
  l,err:=tm.OpenLocalLedger(path);if err!=nil{t.Fatal(err)}
  j,ok:=l.Get("race")
  if !ok||l.Revision()!=2||j.LeaseEpoch!=1||j.State!=tm.JobRunning{t.Fatalf("opener %+v rev=%d",j,l.Revision())}
  ccWrite(t,filepath.Join(root,"ready-"+label),fmt.Sprint(os.Getpid()))
  if err:=ccWait(filepath.Join(root,"release"),time.Now().Add(15*time.Second));err!=nil{t.Fatal(err)}
  output:=ccPayload(label)
  _,err=l.Complete("race",1,101,output)
  if err==nil {
   if l.Revision()!=3{t.Fatal("winner revision")}
   ccWrite(t,filepath.Join(root,"result-"+label),"WIN")
   t.Logf("WIN pid=%d label=%s output=%s",os.Getpid(),label,ccDigest(output))
   return
  }
  if err.Error()!="SNAPSHOT_ALREADY_EXISTS"||l.Revision()!=2{t.Fatalf("loser %v rev=%d",err,l.Revision())}
  // Both attempts returned before counting; do not assume ordering of child exit.
  before,nbytes:=ccCount(t,path)
  for i:=0;i<4;i++ {
   if _,err=l.Complete("race",1,101,output);err==nil||err.Error()!="SNAPSHOT_ALREADY_EXISTS"{t.Fatalf("duplicate retry %v",err)}
  }
  after,abytes:=ccCount(t,path)
  if after!=before||abytes!=nbytes{t.Fatalf("same payload changed storage %d/%d -> %d/%d",before,nbytes,after,abytes)}
  for i:=0;i<8;i++ {
   extra:=[]byte(fmt.Sprintf("distinct-%s-%02d",label,i))
   if _,err=l.Complete("race",1,101,extra);err==nil||err.Error()!="SNAPSHOT_ALREADY_EXISTS"{t.Fatalf("distinct retry %v",err)}
  }
  final,fbytes:=ccCount(t,path)
  if final-after!=8||fbytes-abytes!=8*int64(len("distinct-a-00"))||l.Revision()!=2{t.Fatalf("unexpected growth %d %d rev=%d",final-after,fbytes-abytes,l.Revision())}
  ccWrite(t,filepath.Join(root,"result-"+label),"LOSE")
  t.Logf("LOSER pid=%d label=%s same_payload_delta=%d distinct_count_delta=%d distinct_bytes_delta=%d cached_revision=%d",os.Getpid(),label,after-before,final-after,fbytes-abytes,l.Revision())
  return
 }
 root:=t.TempDir()
 path:=filepath.Join(root,"journal")
 l,err:=tm.OpenLocalLedger(path);if err!=nil{t.Fatal(err)}
 source:=[]byte("[2,4,8]")
 req:=tm.Request{ID:"race",Operation:"sum",SourceSHA256:ccDigest(source),Units:3,Entitled:true,Rights:true,LocalOnly:true}
 candidates:=[]tm.Candidate{{ID:"local-sum",Tier:tm.StudioFull,Location:"local",Qualified:true,Probed:true,Operations:[]string{"sum"},CapacityUnits:64}}
 if _,err=l.Submit(req,candidates,source);err!=nil{t.Fatal(err)}
 if _,err=l.Claim("race",100,10);err!=nil||l.Revision()!=2{t.Fatalf("claim %v",err)}
 exe,err:=os.Executable();if err!=nil{t.Fatal(err)}
 ctx,cancel:=context.WithTimeout(context.Background(),30*time.Second);defer cancel()
 labels:=[]string{"a","b"}
 cmds:=make([]*exec.Cmd,2)
 logs:=make([]bytes.Buffer,2)
 waits:=make([]chan error,2)
 for i,label:=range labels {
  cmds[i]=exec.CommandContext(ctx,exe,"-test.run=^TestCompetingCompletionCustody$","-test.v")
  cmds[i].Env=append(os.Environ(),"TD06_CC_ROOT="+root,"TD06_CC_LABEL="+label)
  cmds[i].Stdout,cmds[i].Stderr=&logs[i],&logs[i]
  if err=cmds[i].Start();err!=nil{t.Fatal(err)}
  waits[i]=make(chan error,1)
  go func(i int){waits[i]<-cmds[i].Wait()}(i)
 }
 for i,label:=range labels {
  ready:=filepath.Join(root,"ready-"+label)
  if err=ccWait(ready,time.Now().Add(12*time.Second));err!=nil{t.Fatal(err)}
  if ccRead(t,ready)!=fmt.Sprint(cmds[i].Process.Pid)||cmds[i].Process.Pid==os.Getpid(){t.Fatal("not independent process")}
 }
 if cmds[0].Process.Pid==cmds[1].Process.Pid{t.Fatal("same PID")}
 ccWrite(t,filepath.Join(root,"release"),"go")
 for i:=range labels {
  if err=<-waits[i];err!=nil{t.Fatalf("child %s %v\n%s",labels[i],err,logs[i].String())}
  t.Logf("child %s:\n%s",labels[i],logs[i].String())
 }
 winner,loser:="",""
 for _,label:=range labels {
  switch ccRead(t,filepath.Join(root,"result-"+label)){case "WIN":winner=label;case "LOSE":loser=label;default:t.Fatal("bad result")}
 }
 if winner==""||loser==""{t.Fatal("not exactly one winner and one loser")}
 l,err=tm.OpenLocalLedger(path);if err!=nil||l.Revision()!=3{t.Fatalf("reopen %v",err)}
 j,ok:=l.Get("race")
 if !ok||j.State!=tm.JobComplete||j.LeaseEpoch!=1||j.OutputSHA256!=ccDigest(ccPayload(winner))||j.SourceSHA256!=ccDigest(source){t.Fatalf("terminal job %+v",j)}
 values:=[][]byte{source,ccPayload(winner),ccPayload(loser)}
 for i:=0;i<8;i++{values=append(values,[]byte(fmt.Sprintf("distinct-%s-%02d",loser,i)))}
 var expectedBytes int64
 for _,v:=range values{
  b,err:=l.ReadObject(ccDigest(v));if err!=nil||!bytes.Equal(b,v){t.Fatalf("object %s: %v",ccDigest(v),err)}
  expectedBytes+=int64(len(v))
 }
 n,b:=ccCount(t,path)
 if n!=11||b!=expectedBytes{t.Fatalf("objects count=%d bytes=%d expected=%d",n,b,expectedBytes)}
 if _,err=l.Complete("race",1,102,ccPayload(loser));err==nil||err.Error()!="STALE_OR_EXPIRED_LEASE"{t.Fatalf("fresh loser %v",err)}
 if _,err=l.Complete("race",1,102,ccPayload(winner));err!=nil||l.Revision()!=3{t.Fatalf("winner replay %v",err)}
 n2,b2:=ccCount(t,path)
 if n2!=n||b2!=b{t.Fatal("fresh retry storage growth")}
 for i:=1;i<=3;i++{raw,err:=os.ReadFile(filepath.Join(path,fmt.Sprintf("snapshot-%016d.json",i)));if err!=nil{t.Fatal(err)};t.Logf("snapshot %d SHA256 %s",i,ccDigest(raw))}
 t.Logf("PASS winner=%s loser=%s revision=%d objects=%d bytes=%d unreferenced_count=9 unreferenced_bytes=%d fresh_retry_delta=0",winner,loser,l.Revision(),n,b,b-int64(len(source)+len(ccPayload(winner))))
}
