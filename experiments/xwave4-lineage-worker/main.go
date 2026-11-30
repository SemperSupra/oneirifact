// Standalone research consumer of the existing local-only experimental ledger.
package main

import (
 "bufio"
 "bytes"
 "context"
 "crypto/sha256"
 "encoding/json"
 "fmt"
 "io"
 "os"
 "os/exec"
 "path/filepath"
 "sort"
 "time"

 tm "github.com/SemperSupra/oneirifact/experiments/tier-matrix"
)

const graphPin = "3d1c7c1cb71fe52558c9d69c2ec7a4265bd17e56cca35656ff939911a6bbffa1"
const allPin = "61e3fe1118f69d0a12c5f66398be3cf706fb02734bddf36ab31de0fc16cdcab6"

var checkedRelations = map[string]bool{
 "contains_verified_catalog":true, "inventory_sha256_verified":true,
 "source_lock_sha256_verified":true, "scene_projection_verified":true,
 "plan_families_projection_verified":true, "glb_extras_source_pin_verified":true,
}

func require(ok bool, msg string) { if !ok { panic(msg) } }
func must[T any](v T,e error) T { if e!=nil {panic(e)};return v }
func sha(b []byte) string { return fmt.Sprintf("%x",sha256.Sum256(b)) }
func check(err error) { if err!=nil {panic(err)} }
func reject(err error, msg string) { require(err!=nil && err.Error()==msg,fmt.Sprintf("expected %s; got %v",msg,err)) }

func queries(raw []byte,mode string) []byte {
 require(sha(raw)==graphPin,"frozen graph pin")
 require(mode=="all"||mode=="checked","mode")
 var g struct { Nodes [][]json.RawMessage `json:"nodes"`; Edges [][]string `json:"edges"` }
 check(json.Unmarshal(raw,&g))
 require(len(g.Nodes)==36 && len(g.Edges)==70,"frozen inventory")
 ids:=map[string]bool{}; keys:=[]string{}
 for _,n:=range g.Nodes {
  require(len(n)==4,"node shape")
  var id string;check(json.Unmarshal(n[0],&id))
  require(id!=""&&!ids[id],"unique node")
  ids[id]=true;keys=append(keys,id)
 }
 sort.Strings(keys)
 seenEdges:=map[[3]string]bool{}
 up,down:=map[string][]string{},map[string][]string{}
 for _,e:=range g.Edges {
  require(len(e)==3 && ids[e[0]] && ids[e[1]] && e[0]!=e[1],"edge shape")
  k:=[3]string{e[0],e[1],e[2]}
  require(!seenEdges[k],"duplicate edge");seenEdges[k]=true
  if mode=="checked"&&!checkedRelations[e[2]] {continue}
  up[e[0]]=append(up[e[0]],e[1]);down[e[1]]=append(down[e[1]],e[0])
 }
 results:=make([][]any,0,2*len(keys))
 for _,id:=range keys {
  for _,reverse:=range []bool{false,true} {
   adj:=up;if reverse {adj=down}
   pending:=append([]string{},adj[id]...);seen:=map[string]bool{}
   for len(pending)>0 {
    x:=pending[len(pending)-1];pending=pending[:len(pending)-1]
    if !seen[x] {seen[x]=true;pending=append(pending,adj[x]...)}
   }
   require(!seen[id],"cyclic graph")
   out:=[]string{};for x:=range seen {out=append(out,x)};sort.Strings(out)
   results=append(results,[]any{id,reverse,out})
  }
 }
 rawOut:=append(must(json.Marshal(results)),'\n')
 if mode=="all" {require(sha(rawOut)==allPin,"existing qualified query pin")}
 return rawOut
}

func waiting(exe string) *exec.Cmd {
 c:=exec.Command(exe,"wait")
 out:=must(c.StdoutPipe());check(c.Start())
 ready:=make(chan bool,1)
 go func(){line,e:=bufio.NewReader(out).ReadString('\n');ready<- e==nil&&line=="ready\n"}()
 select {case ok:=<-ready:if ok{return c};case <-time.After(5*time.Second):}
 _=c.Process.Kill();_=c.Wait();panic("worker not ready")
}
func kill(c *exec.Cmd) {check(c.Process.Kill());require(c.Wait()!=nil,"killed worker succeeded")}

func run(mode,graphPath,dir string) {
 raw:=must(os.ReadFile(graphPath))
 require(sha(raw)==graphPin,"graph source pin")
 require(mode=="all"||mode=="checked","mode")
 check(os.Mkdir(dir,0700))
 root:=filepath.Join(dir,"journal")
 l:=must(tm.OpenLocalLedger(root))
 op:="lineage-"+mode
 req:=tm.Request{ID:"query",SourceSHA256:graphPin,Operation:op,Units:1,Entitled:true,Rights:true,LocalOnly:true}
 providers:=[]tm.Candidate{{ID:"fixture-worker",Tier:tm.StudioFull,Location:"local",Qualified:true,Probed:true,Operations:[]string{"lineage-all","lineage-checked"},CapacityUnits:1}}
 denied:=req;denied.Rights=false
 _,err:=l.Submit(denied,providers,raw);reject(err,"POLICY_REJECTED: RIGHTS_REQUIRED")
 _,err=l.Submit(req,providers,append(append([]byte{},raw...),' '));reject(err,"INVALID_JOB_SOURCE")
 require(l.Revision()==0,"denied request mutated journal")
 must(l.Submit(req,providers,raw));rev:=l.Revision()
 must(l.Submit(req,providers,raw));require(l.Revision()==rev,"idempotency")
 conflict:=req;if mode=="all"{conflict.Operation="lineage-checked"}else{conflict.Operation="lineage-all"}
 _,err=l.Submit(conflict,providers,raw);reject(err,"IDEMPOTENCY_CONFLICT")
 first:=must(l.Claim("query",10,5))
 exe:=must(os.Executable());kill(waiting(exe))
 l=must(tm.OpenLocalLedger(root))
 second:=must(l.Claim("query",15,5));require(second.LeaseEpoch>first.LeaseEpoch,"epoch")
 ctx,cancel:=context.WithTimeout(context.Background(),10*time.Second);defer cancel()
 cmd:=exec.CommandContext(ctx,exe,"worker",mode);cmd.Stdin=bytes.NewReader(must(l.ReadObject(graphPin)))
 output:=must(cmd.Output())
 // Parent validates the result envelope and exact known pin for all-edge mode.
 var rows [][]json.RawMessage;check(json.Unmarshal(output,&rows));require(len(rows)==72,"result envelope")
 if mode=="all"{require(sha(output)==allPin,"all-edge query result")}
 _,err=l.Complete("query",first.LeaseEpoch,16,output);reject(err,"STALE_OR_EXPIRED_LEASE")
 completed:=must(l.Complete("query",second.LeaseEpoch,17,output))
 rev=l.Revision();must(l.Complete("query",second.LeaseEpoch,17,output));require(l.Revision()==rev,"completion replay")
 req.ID="cancel";must(l.Submit(req,providers,raw));c:=must(l.Claim("cancel",18,5))
 child:=waiting(exe);must(l.Cancel("cancel"));kill(child)
 _,err=l.Complete("cancel",c.LeaseEpoch,19,output);reject(err,"STALE_OR_EXPIRED_LEASE")
 l=must(tm.OpenLocalLedger(root))
 done,ok:=l.Get("query");require(ok&&done.State==tm.JobComplete&&done.OutputSHA256==sha(output),"reopen completed")
 stopped,ok:=l.Get("cancel");require(ok&&stopped.State==tm.JobCancelled&&stopped.OutputSHA256=="","reopen cancelled")
 require(bytes.Equal(must(l.ReadObject(completed.OutputSHA256)),output)&&bytes.Equal(must(l.ReadObject(graphPin)),raw),"object readback")
 check(os.WriteFile(filepath.Join(dir,"queries.json"),output,0600))
 report:=map[string]any{"schema":"construction-lineage-worker-witness/v1","status":"PASS","mode":mode,"source_sha256":graphPin,"result_sha256":sha(output),"queries":len(rows),"operation":op,"first_epoch":first.LeaseEpoch,"recovered_epoch":second.LeaseEpoch,"journal_revision":l.Revision(),"controls":[]string{"rights_denied","source_mismatch","idempotent_submit","operation_conflict","actual_worker_kill","stale_completion","idempotent_completion","cancelled_completion","reopen_exact_objects"},"scope":"public fixture local-only logical-clock experiment; no MCP, authentication, distributed or product acceptance"}
 b:=append(must(json.MarshalIndent(report,"","  ")),'\n')
 check(os.WriteFile(filepath.Join(dir,"worker-receipt.json"),b,0600));fmt.Print(string(b))
}

func main(){
 switch {
 case len(os.Args)==2&&os.Args[1]=="wait":fmt.Println("ready");time.Sleep(30*time.Second)
 case len(os.Args)==3&&os.Args[1]=="worker":
  raw:=must(io.ReadAll(io.LimitReader(os.Stdin,128*1024+1)))
  require(len(raw)<=128*1024,"input budget");_,e:=os.Stdout.Write(queries(raw,os.Args[2]));check(e)
 case len(os.Args)==5&&os.Args[1]=="run":run(os.Args[2],os.Args[3],os.Args[4])
 default:fmt.Fprintln(os.Stderr,"usage: lineage-worker run MODE GRAPH NEW_DIRECTORY");os.Exit(2)
 }
}
