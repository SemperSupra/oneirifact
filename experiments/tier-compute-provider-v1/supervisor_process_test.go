// Original public-safe diagnostic. Not a multi-process job service.
package provider

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"testing"
	"time"

	tm "github.com/SemperSupra/oneirifact/experiments/tier-matrix"
)

type claimWitness struct {
	PID int `json:"pid"`
	Before uint64 `json:"before"`
	After uint64 `json:"after"`
	Epoch uint64 `json:"epoch"`
	Error string `json:"error"`
}

func fenceHash(b []byte) string {
	h := sha256.Sum256(b)
	return hex.EncodeToString(h[:])
}

func fenceWait(path string, deadline time.Time) error {
	for time.Now().Before(deadline) {
		if _, err := os.Stat(path); err == nil { return nil } else if !os.IsNotExist(err) { return err }
		time.Sleep(10*time.Millisecond)
	}
	return fmt.Errorf("barrier timeout: %s", filepath.Base(path))
}

func fenceWrite(t *testing.T, path string, b []byte) {
	t.Helper()
	if err := os.WriteFile(path, b, 0o600); err != nil { t.Fatal(err) }
}

func TestSupervisorProcessFence(t *testing.T) {
	if name := os.Getenv("TD06_FENCE_CHILD"); name != "" {
		root := os.Getenv("TD06_FENCE_ROOT")
		ledger, err := tm.OpenLocalLedger(filepath.Join(root, "journal"))
		if err != nil { t.Fatal(err) }
		w := claimWitness{PID:os.Getpid(), Before:ledger.Revision()}
		fenceWrite(t, filepath.Join(root, "ready-"+name), []byte("ready"))
		if err := fenceWait(filepath.Join(root,"release"), time.Now().Add(15*time.Second)); err != nil { t.Fatal(err) }
		job, err := ledger.Claim("race",100,10)
		w.After, w.Epoch = ledger.Revision(), job.LeaseEpoch
		if err != nil { w.Error = err.Error() }
		raw, err := json.Marshal(w)
		if err != nil { t.Fatal(err) }
		fenceWrite(t, filepath.Join(root,"receipt-"+name), raw)
		t.Logf("child %s %s",name,raw)
		return
	}
	root := t.TempDir()
	path := filepath.Join(root,"journal")
	ledger, err := tm.OpenLocalLedger(path)
	if err != nil { t.Fatal(err) }
	source := []byte("[7,-1,13]")
	pin := fenceHash(source)
	req := tm.Request{ID:"race",Operation:"sum",SourceSHA256:pin,Units:3,Entitled:true,Rights:true,LocalOnly:true}
	candidates := []tm.Candidate{{ID:"local-sum",Tier:tm.StudioFull,Location:"local",Qualified:true,Probed:true,Operations:[]string{"sum"},CapacityUnits:64}}
	if _,err := ledger.Submit(req,candidates,source);err != nil {t.Fatal(err)}
	if ledger.Revision()!=1 {t.Fatal("unexpected initial revision")}
	exe, err := os.Executable()
	if err != nil {t.Fatal(err)}
	ctx,cancel := context.WithTimeout(context.Background(),30*time.Second)
	defer cancel()
	type child struct { name string; cmd *exec.Cmd; buf *bytes.Buffer; done chan error }
	children := []*child{}
	for _,name := range []string{"a","b"} {
		buf := new(bytes.Buffer)
		cmd := exec.CommandContext(ctx,exe,"-test.run=^TestSupervisorProcessFence$","-test.v")
		cmd.Env = append(os.Environ(),"TD06_FENCE_CHILD="+name,"TD06_FENCE_ROOT="+root)
		cmd.Stdout,cmd.Stderr = buf,buf
		c := &child{name:name,cmd:cmd,buf:buf,done:make(chan error,1)}
		if err := cmd.Start();err != nil {t.Fatal(err)}
		children=append(children,c)
		go func(c *child){c.done<-c.cmd.Wait()}(c)
	}
	for _,c := range children {
		if err := fenceWait(filepath.Join(root,"ready-"+c.name),time.Now().Add(12*time.Second));err != nil {t.Fatal(err)}
	}
	fenceWrite(t,filepath.Join(root,"release"),[]byte("go"))
	wins,losses:=0,0
	pids:=map[int]bool{}
	for _,c:=range children {
		if err:=<-c.done;err!=nil {t.Fatalf("child %s: %v: %s",c.name,err,c.buf.String())}
		t.Logf("child raw %s:\n%s",c.name,c.buf.String())
		raw,err:=os.ReadFile(filepath.Join(root,"receipt-"+c.name))
		if err!=nil {t.Fatal(err)}
		var w claimWitness
		if err:=json.Unmarshal(raw,&w);err!=nil {t.Fatal(err)}
		if w.PID==os.Getpid()||w.PID!=c.cmd.Process.Pid||pids[w.PID]||w.Before!=1 {t.Fatalf("not independent pre-opened process: %+v",w)}
		pids[w.PID]=true
		switch {
		case w.Error==""&&w.After==2&&w.Epoch==1:wins++
		case w.Error=="SNAPSHOT_ALREADY_EXISTS"&&w.After==1:losses++
		default:t.Fatalf("unexpected claim outcome: %+v",w)
		}
	}
	if wins!=1||losses!=1 {t.Fatalf("expected one winner/loser: %d/%d",wins,losses)}
	ledger,err=tm.OpenLocalLedger(path)
	if err!=nil||ledger.Revision()!=2 {t.Fatalf("reopen after race: %v",err)}
	job,ok:=ledger.Get("race")
	if !ok||job.LeaseEpoch!=1||job.State!=tm.JobRunning||job.LeaseUntil!=110 {t.Fatalf("wrong durable winner: %+v",job)}
	if _,err:=ledger.Claim("race",105,10);err==nil||err.Error()!="CLAIM_CONFLICT"||ledger.Revision()!=2 {t.Fatalf("active claim not denied: %v",err)}
	t.Log("PASS two independent processes opened revision 1; exactly one claim, one snapshot-exists denial; reopened winner intact")
	next,err:=ledger.Claim("race",110,10)
	if err!=nil||next.LeaseEpoch!=2||ledger.Revision()!=3 {t.Fatalf("reclaim: %+v %v",next,err)}
	out:=[]byte(pin+":3:19\n")
	if _,err:=ledger.Complete("race",1,111,out);err==nil||err.Error()!="STALE_OR_EXPIRED_LEASE"||ledger.Revision()!=3 {t.Fatalf("stale completion not denied: %v",err)}
	done,err:=ledger.Complete("race",2,111,out)
	if err!=nil||done.OutputSHA256!=fenceHash(out)||ledger.Revision()!=4 {t.Fatalf("completion: %+v %v",done,err)}
	ledger,err=tm.OpenLocalLedger(path)
	if err!=nil||ledger.Revision()!=4 {t.Fatalf("terminal reopen: %v",err)}
	stored,ok:=ledger.Get("race")
	if !ok||stored.State!=tm.JobComplete||stored.LeaseEpoch!=2||stored.OutputSHA256!=fenceHash(out) {t.Fatalf("wrong stored result: %+v",stored)}
	for _,item:=range [][]byte{source,out} {
		raw,err:=ledger.ReadObject(fenceHash(item))
		if err!=nil||!bytes.Equal(raw,item) {t.Fatalf("object custody: %v",err)}
	}
	for i:=1;i<=4;i++ {
		raw,err:=os.ReadFile(filepath.Join(path,fmt.Sprintf("snapshot-%016d.json",i)))
		if err!=nil {t.Fatal(err)}
		t.Logf("snapshot %d SHA256 %s",i,fenceHash(raw))
	}
	t.Logf("PASS epoch 1 fenced after epoch 2 reclaim; durable source %s output %s",pin,fenceHash(out))
}
