// Original public-safe diagnostic, not a production multiprocess service.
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

func stalePin(b []byte) string { h := sha256.Sum256(b); return hex.EncodeToString(h[:]) }

func staleWait(path string, deadline time.Time) error {
 for time.Now().Before(deadline) {
  if _, err := os.Stat(path); err == nil { return nil } else if !os.IsNotExist(err) { return err }
  time.Sleep(10*time.Millisecond)
 }
 return fmt.Errorf("barrier timeout: %s", filepath.Base(path))
}

func stalePut(t *testing.T, path string, b []byte) {
 t.Helper()
 if err := os.WriteFile(path, b, 0600); err != nil { t.Fatal(err) }
}

func TestStaleOpenerCompletion(t *testing.T) {
 stale := []byte("historical-output")
 fresh := []byte("current-output")
 if root := os.Getenv("TD06_STALE_ROOT"); root != "" {
  ledger, err := tm.OpenLocalLedger(filepath.Join(root,"journal"))
  if err != nil { t.Fatal(err) }
  job,ok := ledger.Get("race")
  if !ok || ledger.Revision()!=2 || job.LeaseEpoch!=1 || job.State!=tm.JobRunning { t.Fatalf("bad stale opener: %+v",job) }
  stalePut(t,filepath.Join(root,"ready"),[]byte(fmt.Sprint(os.Getpid())))
  if err := staleWait(filepath.Join(root,"release"),time.Now().Add(15*time.Second)); err != nil { t.Fatal(err) }
  _,err=ledger.Complete("race",1,109,stale)
  if err==nil || err.Error()!="SNAPSHOT_ALREADY_EXISTS" || ledger.Revision()!=2 { t.Fatalf("stale commit: rev=%d err=%v",ledger.Revision(),err) }
  t.Logf("STALE pid=%d cached_revision=%d result=%v",os.Getpid(),ledger.Revision(),err)
  return
 }
 root:=t.TempDir()
 path:=filepath.Join(root,"journal")
 ledger,err:=tm.OpenLocalLedger(path)
 if err!=nil { t.Fatal(err) }
 source:=[]byte("[7,-1,13]")
 pin:=stalePin(source)
 req:=tm.Request{ID:"race",Operation:"sum",SourceSHA256:pin,Units:3,Entitled:true,Rights:true,LocalOnly:true}
 candidates:=[]tm.Candidate{{ID:"local-sum",Tier:tm.StudioFull,Location:"local",Qualified:true,Probed:true,Operations:[]string{"sum"},CapacityUnits:64}}
 if _,err=ledger.Submit(req,candidates,source);err!=nil {t.Fatal(err)}
 if _,err=ledger.Claim("race",100,10);err!=nil || ledger.Revision()!=2 {t.Fatalf("claim: %v",err)}
 exe,err:=os.Executable()
 if err!=nil {t.Fatal(err)}
 ctx,cancel:=context.WithTimeout(context.Background(),30*time.Second)
 defer cancel()
 cmd:=exec.CommandContext(ctx,exe,"-test.run=^TestStaleOpenerCompletion$","-test.v")
 cmd.Env=append(os.Environ(),"TD06_STALE_ROOT="+root)
 var log bytes.Buffer
 cmd.Stdout,cmd.Stderr=&log,&log
 if err=cmd.Start();err!=nil {t.Fatal(err)}
 done:=make(chan error,1)
 go func(){done<-cmd.Wait()}()
 if err=staleWait(filepath.Join(root,"ready"),time.Now().Add(12*time.Second));err!=nil {t.Fatal(err)}
 pid,err:=os.ReadFile(filepath.Join(root,"ready"))
 if err!=nil || string(pid)!=fmt.Sprint(cmd.Process.Pid) || cmd.Process.Pid==os.Getpid() {t.Fatalf("independent process: %q %v",pid,err)}
 reclaimed,err:=ledger.Claim("race",110,10)
 if err!=nil || reclaimed.LeaseEpoch!=2 || ledger.Revision()!=3 {t.Fatalf("reclaim: %+v %v",reclaimed,err)}
 stalePut(t,filepath.Join(root,"release"),[]byte("go"))
 if err=<-done;err!=nil {t.Fatalf("child: %v %s",err,log.String())}
 t.Logf("child output:\n%s",log.String())
 ledger,err=tm.OpenLocalLedger(path)
 if err!=nil || ledger.Revision()!=3 {t.Fatalf("reopen after stale completion: %v",err)}
 job,ok:=ledger.Get("race")
 if !ok || job.State!=tm.JobRunning || job.LeaseEpoch!=2 || job.OutputSHA256!="" {t.Fatalf("stale result changed authority: %+v",job)}
 // A rejected stale snapshot can leave an unreferenced immutable object.
 raw,err:=ledger.ReadObject(stalePin(stale))
 if err==nil {
  if !bytes.Equal(raw,stale) {t.Fatal("orphan digest mismatch")}
  t.Logf("OBSERVED_UNREFERENCED_OBJECT bytes=%d sha256=%s",len(raw),stalePin(stale))
 } else if os.IsNotExist(err) {t.Log("NO_UNREFERENCED_OBJECT")} else {t.Fatal(err)}
 if _,err=ledger.Complete("race",1,111,stale);err==nil || err.Error()!="STALE_OR_EXPIRED_LEASE" || ledger.Revision()!=3 {t.Fatalf("fresh stale denial: %v",err)}
 accepted,err:=ledger.Complete("race",2,111,fresh)
 if err!=nil || accepted.OutputSHA256!=stalePin(fresh) || ledger.Revision()!=4 {t.Fatalf("current completion: %+v %v",accepted,err)}
 ledger,err=tm.OpenLocalLedger(path)
 if err!=nil || ledger.Revision()!=4 {t.Fatalf("final reopen: %v",err)}
 job,ok=ledger.Get("race")
 if !ok || job.State!=tm.JobComplete || job.LeaseEpoch!=2 || job.OutputSHA256!=stalePin(fresh) {t.Fatalf("terminal job: %+v",job)}
 for _,value:=range [][]byte{source,fresh} {
  raw,err:=ledger.ReadObject(stalePin(value))
  if err!=nil || !bytes.Equal(raw,value) {t.Fatalf("object custody: %v",err)}
 }
 for i:=1;i<=4;i++ {
  raw,err:=os.ReadFile(filepath.Join(path,fmt.Sprintf("snapshot-%016d.json",i)))
  if err!=nil {t.Fatal(err)}
  t.Logf("snapshot %d SHA256 %s",i,stalePin(raw))
 }
 t.Logf("PASS stale process denied after reclaim; source %s current output %s",pin,stalePin(fresh))
}
