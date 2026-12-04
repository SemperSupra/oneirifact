package provider
import("bufio";"bytes";"context";"crypto/sha256";"encoding/hex";"fmt";"os";"os/exec";"path/filepath";"strings";"testing";"time"; tm "github.com/SemperSupra/oneirifact/experiments/tier-matrix")
func digest(b []byte)string{h:=sha256.Sum256(b);return hex.EncodeToString(h[:])}
func probe(path,pin string)error{
 if !filepath.IsAbs(path){return fmt.Errorf("absolute executable required")}
 b,e:=os.ReadFile(path);if e!=nil||digest(b)!=pin{return fmt.Errorf("provider identity mismatch")}
 ctx,cancel:=context.WithTimeout(context.Background(),2*time.Second);defer cancel()
 out,e:=exec.CommandContext(ctx,path,"--probe").Output()
 if e!=nil||string(out)!="local-sum/v1\n"{return fmt.Errorf("provider probe failed")}
 return nil
}
func execute(path,pin string,source []byte)([]byte,error){
 if e:=probe(path,pin);e!=nil{return nil,e}
 ctx,cancel:=context.WithTimeout(context.Background(),2*time.Second);defer cancel()
 cmd:=exec.CommandContext(ctx,path,"--derive");cmd.Stdin=bytes.NewReader(source)
 return cmd.Output()
}
func TestActualProvider(t *testing.T){
 path:=os.Getenv("TD06_WORKER"); pin:=os.Getenv("TD06_WORKER_SHA256")
 if e:=probe(path,pin);e!=nil{t.Fatal(e)}
 if probe(path,"wrong")==nil||probe(path+".missing",pin)==nil{t.Fatal("unverified provider admitted")}
 t.Log("PASS executable discovery and negative identity",pin)
 root:=t.TempDir();l,e:=tm.OpenLocalLedger(root);if e!=nil{t.Fatal(e)}
 src:=[]byte("[2,-3,11]"); sh:=digest(src); expected:=[]byte(sh+":3:10\n")
 r:=tm.Request{ID:"derived",Operation:"sum",SourceSHA256:sh,Units:3,Entitled:true,Rights:true,LocalOnly:true}
 c:=tm.Candidate{ID:"local-sum",Tier:tm.StudioFull,Location:"local",Qualified:true,Probed:true,Operations:[]string{"sum"},CapacityUnits:64}
 denied:=r;denied.Units=65
 if _,e=l.Submit(denied,[]tm.Candidate{c},src);e==nil{t.Fatal("capacity admitted")}
 denied=r;denied.Rights=false;if _,e=l.Submit(denied,[]tm.Candidate{c},src);e==nil{t.Fatal("rights admitted")}
 denied=r;denied.SourceSHA256=digest([]byte("other"));if _,e=l.Submit(denied,[]tm.Candidate{c},src);e==nil{t.Fatal("source mismatch admitted")}
 remote:=tm.Candidate{ID:"remote",Tier:tm.ComputeOptional,Location:"remote",Qualified:true,Probed:true,Operations:[]string{"sum"},CapacityUnits:64,EstimatedCostMinor:1,Currency:"EUR"}
 denied=r;denied.LocalOnly=false;denied.RemoteConsent=&tm.Consent{RequestID:r.ID,SourceSHA256:sh,Operation:"sum",ProviderID:"remote",SourceTransfer:true,MaxUnits:3,MaxCostMinor:0,Currency:"EUR"}
 if _,e=l.Submit(denied,[]tm.Candidate{remote},src);e==nil{t.Fatal("cost admitted")}
 denied.RemoteConsent=nil;if _,e=l.Submit(denied,[]tm.Candidate{remote},src);e==nil{t.Fatal("missing consent admitted")}
 if l.Revision()!=0{t.Fatal("denial mutated ledger")}
 t.Log("PASS capacity rights source cost and consent negatives")
 if _,e=l.Submit(r,[]tm.Candidate{c},src);e!=nil{t.Fatal(e)}
 rev:=l.Revision();if _,e=l.Submit(r,[]tm.Candidate{c},src);e!=nil||l.Revision()!=rev{t.Fatal("non-idempotent submit",e)}
 first,e:=l.Claim(r.ID,100,10);if e!=nil{t.Fatal(e)}
 out,e:=execute(path,pin,src);if e!=nil||!bytes.Equal(out,expected){t.Fatal("derived oracle",string(out),e)}
 l,e=tm.OpenLocalLedger(root);if e!=nil{t.Fatal(e)}
 second,e:=l.Claim(r.ID,110,10);if e!=nil||second.LeaseEpoch!=first.LeaseEpoch+1{t.Fatal("fence recovery",second,e)}
 if _,e=l.Complete(r.ID,first.LeaseEpoch,111,out);e==nil{t.Fatal("stale worker accepted")}
 out,e=execute(path,pin,src);if e!=nil||!bytes.Equal(out,expected){t.Fatal("second worker oracle",e)}
 done,e:=l.Complete(r.ID,second.LeaseEpoch,111,out);if e!=nil||done.OutputSHA256!=digest(expected){t.Fatal("derived receipt",done,e)}
 l,e=tm.OpenLocalLedger(root);if e!=nil{t.Fatal(e)}
 saved,e:=l.ReadObject(sh);if e!=nil||!bytes.Equal(saved,src){t.Fatal("source changed",e)}
 saved,e=l.ReadObject(done.OutputSHA256);if e!=nil||!bytes.Equal(saved,expected){t.Fatal("output changed",e)}
 t.Log("PASS actual derived process, recovery, stale fence, exact source and output",sh,done.OutputSHA256)
 r.ID="cancel";if _,e=l.Submit(r,[]tm.Candidate{c},src);e!=nil{t.Fatal(e)}
 claim,e:=l.Claim(r.ID,112,10);if e!=nil{t.Fatal(e)}
 ctx,cancel:=context.WithTimeout(context.Background(),5*time.Second);defer cancel()
 cmd:=exec.CommandContext(ctx,path,"--wait");stderr,e:=cmd.StderrPipe();if e!=nil{t.Fatal(e)}
 if e=cmd.Start();e!=nil{t.Fatal(e)}
 ready,e:=bufio.NewReader(stderr).ReadString('\n')
 if e!=nil||strings.TrimSpace(ready)!="READY"{cancel();_ =cmd.Wait();t.Fatal("no real child handshake",e)}
 cancel();if e=cmd.Wait();e==nil{t.Fatal("cancelled child exited successfully")}
 if _,e=l.Cancel(r.ID);e!=nil{t.Fatal(e)}
 if _,e=l.Complete(r.ID,claim.LeaseEpoch,113,out);e==nil{t.Fatal("late cancelled worker accepted")}
 t.Log("PASS actual child handshake, cancellation and late output rejection")
}
