// Research-only checkpoint consumer of unchanged local-only tier-matrix ledger.
package main

import (
 "bufio"
 "bytes"
 "context"
 "crypto/sha256"
 "encoding/json"
 "errors"
 "fmt"
 "io"
 "os"
 "os/exec"
 "path/filepath"
 "sort"
 "runtime"
 "syscall"
 "strconv"
 "time"

 tm "github.com/SemperSupra/oneirifact/experiments/tier-matrix"
)

const graphPin="3d1c7c1cb71fe52558c9d69c2ec7a4265bd17e56cca35656ff939911a6bbffa1"
var resultPins=map[string]string{"all":"61e3fe1118f69d0a12c5f66398be3cf706fb02734bddf36ab31de0fc16cdcab6","checked":"128f0cf32ddfae1b168d424170091adbe51dd8bbf2d6bdfa4cfb544ca47a74db"}
var checked=map[string]bool{"contains_verified_catalog":true,"inventory_sha256_verified":true,"source_lock_sha256_verified":true,"scene_projection_verified":true,"plan_families_projection_verified":true,"glb_extras_source_pin_verified":true}

func require(ok bool,s string){if !ok{panic(s)}}
func must[T any](v T,e error)T{if e!=nil{panic(e)};return v}
func check(e error){if e!=nil{panic(e)}}
func digest(b []byte)string{return fmt.Sprintf("%x",sha256.Sum256(b))}
func enc(v any)[]byte{return append(must(json.Marshal(v)),'\n')}
func reject(e error,s string){require(e!=nil&&e.Error()==s,fmt.Sprintf("expected %s: %v",s,e))}

type graph struct { keys []string; up,down map[string][]string }
func parse(raw []byte,mode string)graph{
 require(digest(raw)==graphPin&&resultPins[mode]!="","graph or mode pin")
 var x struct{Nodes [][]json.RawMessage;Edges [][]string}
 check(json.Unmarshal(raw,&x));require(len(x.Nodes)==36&&len(x.Edges)==70,"inventory")
 g:=graph{up:map[string][]string{},down:map[string][]string{}}
 ids:=map[string]bool{}
 for _,n:=range x.Nodes{require(len(n)==4,"node shape");var id string;check(json.Unmarshal(n[0],&id));require(id!=""&&!ids[id],"node identity");ids[id]=true;g.keys=append(g.keys,id)}
 sort.Strings(g.keys)
 for _,e:=range x.Edges{require(len(e)==3&&ids[e[0]]&&ids[e[1]],"edge shape");if mode=="checked"&&!checked[e[2]]{continue};g.up[e[0]]=append(g.up[e[0]],e[1]);g.down[e[1]]=append(g.down[e[1]],e[0])}
 return g
}
func (g graph) row(i int)json.RawMessage{
 key:=g.keys[i/2];reverse:=i%2==1;adj:=g.up;if reverse{adj=g.down}
 todo:=append([]string{},adj[key]...);seen:=map[string]bool{}
 for len(todo)>0{x:=todo[len(todo)-1];todo=todo[:len(todo)-1];if !seen[x]{seen[x]=true;todo=append(todo,adj[x]...)}}
 require(!seen[key],"cycle");out:=[]string{};for x:=range seen{out=append(out,x)};sort.Strings(out)
 return must(json.Marshal([]any{key,reverse,out}))
}
func validRow(raw json.RawMessage,g graph,i int)bool{
 var x []json.RawMessage;if json.Unmarshal(raw,&x)!=nil||len(x)!=3{return false}
 var key string;var reverse bool;var vals []string
 if json.Unmarshal(x[0],&key)!=nil||json.Unmarshal(x[1],&reverse)!=nil||json.Unmarshal(x[2],&vals)!=nil{return false}
 if key!=g.keys[i/2]||reverse!=(i%2==1)||vals==nil||!sort.StringsAreSorted(vals){return false}
 for j,v:=range vals{if v==key||(j>0&&vals[j-1]==v){return false};k:=sort.SearchStrings(g.keys,v);if k==len(g.keys)||g.keys[k]!=v{return false}}
 return true
}
// ACK gating prevents even starting the next query before the parent permits it.
func stream(mode,path string,start int){
 g:=parse(must(os.ReadFile(path)),mode);require(start>=0&&start<72,"cursor")
 ack:=bufio.NewScanner(os.Stdin)
 for i:=start;i<72;i++{
  fmt.Println(string(g.row(i)))
  require(ack.Scan()&&ack.Text()=="next","ack missing")
 }
}
type child struct{cmd *exec.Cmd; in io.WriteCloser; out *bufio.Scanner; cancel context.CancelFunc; done bool}
func spawn(mode,path string,start int)*child{
 ctx,cancel:=context.WithTimeout(context.Background(),15*time.Second)
 c:=exec.CommandContext(ctx,must(os.Executable()),"stream",mode,path,strconv.Itoa(start))
 in:=must(c.StdinPipe());out:=must(c.StdoutPipe());c.Stderr=os.Stderr;check(c.Start())
 s:=bufio.NewScanner(out);s.Buffer(make([]byte,1024),128<<10)
 return &child{cmd:c,in:in,out:s,cancel:cancel}
}
func (c *child) read(g graph,i int)json.RawMessage{
 require(c.out.Scan(),fmt.Sprintf("missing row %d: %v",i,c.out.Err()))
 r:=append(json.RawMessage(nil),c.out.Bytes()...)
 require(validRow(r,g,i),"row shape/order")
 return r
}
func (c *child) next(){_,e:=io.WriteString(c.in,"next\n");check(e)}
func (c *child) cleanup(){
 if c.done{return}
 _=c.cmd.Process.Kill();_=c.in.Close();_=c.cmd.Wait()
 c.done=true;c.cancel()
}
func (c *child) kill(){
 check(c.cmd.Process.Kill());err:=c.cmd.Wait();c.done=true;c.cancel()
 require(err!=nil,"interrupted child succeeded")
}
func (c *child) finish(){
 check(c.in.Close());err:=c.cmd.Wait();c.done=true;c.cancel();check(err)
}

type checkpoint struct {
 Source string `json:"source_sha256"`
 Mode string `json:"mode"`
 Job string `json:"job"`
 Epoch uint64 `json:"lease_epoch"`
 Next int `json:"next_query"`
 Rows []json.RawMessage `json:"rows"`
}
// Strict by default. The separately requested Windows process-only mode
// never claims directory persistence or parent crash/power-loss recovery.
func durable(path string,data []byte,processOnly bool)string{
 f:=must(os.CreateTemp(filepath.Dir(path),".checkpoint-"));defer os.Remove(f.Name());defer f.Close()
 check(f.Chmod(0600));n,e:=f.Write(data);check(e);require(n==len(data),"short write");check(f.Sync());check(f.Close())
 check(os.Link(f.Name(),path))
 d:=must(os.Open(filepath.Dir(path)));syncErr:=d.Sync();check(d.Close())
 status:="FILE_AND_DIRECTORY_SYNC"
 if syncErr!=nil {
  if !(processOnly&&runtime.GOOS=="windows"&&errors.Is(syncErr,syscall.Errno(5))){panic(fmt.Errorf("DIRECTORY_SYNC_REQUIRED: %w",syncErr))}
  status="FILE_SYNC_LINK_READBACK_DIRECTORY_SYNC_DENIED"
 }
 require(bytes.Equal(must(os.ReadFile(path)),data),"published bytes mismatch")
 return status
}
func admit(raw []byte,pin,source,mode,job string,old,newEpoch uint64,cut int,g graph)(checkpoint,error){
 var p checkpoint
 if digest(raw)!=pin{return p,errors.New("CHECKPOINT_DIGEST")}
 d:=json.NewDecoder(bytes.NewReader(raw));d.DisallowUnknownFields()
 if d.Decode(&p)!=nil||d.Decode(new(any))!=io.EOF{return p,errors.New("CHECKPOINT_SCHEMA")}
 if p.Source!=source||p.Mode!=mode||p.Job!=job||p.Epoch!=old||newEpoch<=old{return p,errors.New("CHECKPOINT_BINDING")}
 if p.Next!=cut||p.Next<=0||p.Next>=72||len(p.Rows)!=p.Next{return p,errors.New("CHECKPOINT_CURSOR")}
 for i,r:=range p.Rows{if !validRow(r,g,i){return p,errors.New("CHECKPOINT_ROW")}}
 return p,nil
}
func run(mode,path,dir string,processOnly bool){
 require(!processOnly||runtime.GOOS=="windows","PROCESS_ONLY_WINDOWS_REQUIRED")
 raw:=must(os.ReadFile(path));g:=parse(raw,mode)
 cut:=17;if mode=="checked"{cut=31}
 check(os.Mkdir(dir,0700));root:=filepath.Join(dir,"journal");l:=must(tm.OpenLocalLedger(root))
 op:="lineage-resume-"+mode
 req:=tm.Request{ID:"query",SourceSHA256:graphPin,Operation:op,Units:1,Entitled:true,Rights:true,LocalOnly:true}
 provider:=[]tm.Candidate{{ID:"fixture-worker",Tier:tm.StudioFull,Location:"local",Qualified:true,Probed:true,Operations:[]string{"lineage-resume-all","lineage-resume-checked"},CapacityUnits:1}}
 must(l.Submit(req,provider,raw));first:=must(l.Claim("query",10,5))
 object:=filepath.Join(root,"objects",graphPin)
 require(bytes.Equal(must(l.ReadObject(graphPin)),raw),"journal source")
 p:=checkpoint{Source:graphPin,Mode:mode,Job:"query",Epoch:first.LeaseEpoch,Next:cut,Rows:[]json.RawMessage{}}
 c:=spawn(mode,object,0);defer c.cleanup()
 for i:=0;i<cut;i++{p.Rows=append(p.Rows,c.read(g,i));if i+1<cut{c.next()}}
 cp:=enc(p);pin:=digest(cp);cpPath:=filepath.Join(dir,"checkpoint.json")
 directoryStatus:=durable(cpPath,cp,processOnly) // no next ACK is sent before publication.
 c.kill()
 l=must(tm.OpenLocalLedger(root));second:=must(l.Claim("query",15,5))
 saved:=must(os.ReadFile(cpPath))
 _,e:=admit(append(append([]byte{},saved...),' '),pin,graphPin,mode,"query",first.LeaseEpoch,second.LeaseEpoch,cut,g);reject(e,"CHECKPOINT_DIGEST")
 _,e=admit(saved,pin,"wrong",mode,"query",first.LeaseEpoch,second.LeaseEpoch,cut,g);reject(e,"CHECKPOINT_BINDING")
 _,e=admit(saved,pin,graphPin,"wrong","query",first.LeaseEpoch,second.LeaseEpoch,cut,g);reject(e,"CHECKPOINT_BINDING")
 _,e=admit(saved,pin,graphPin,mode,"other",first.LeaseEpoch,second.LeaseEpoch,cut,g);reject(e,"CHECKPOINT_BINDING")
 _,e=admit(saved,pin,graphPin,mode,"query",first.LeaseEpoch,first.LeaseEpoch,cut,g);reject(e,"CHECKPOINT_BINDING")
 _,e=admit(saved,pin,graphPin,mode,"query",first.LeaseEpoch,second.LeaseEpoch,cut+1,g);reject(e,"CHECKPOINT_CURSOR")
 restored:=must(admit(saved,pin,graphPin,mode,"query",first.LeaseEpoch,second.LeaseEpoch,cut,g))
 c=spawn(mode,object,restored.Next);defer c.cleanup()
 suffix:=[]json.RawMessage{}
 for i:=restored.Next;i<72;i++{suffix=append(suffix,c.read(g,i));c.next()}
 c.finish()
 require(len(suffix)==72-cut,"resumed computation count")
 output:=enc(append(append([]json.RawMessage{},restored.Rows...),suffix...))
 require(digest(output)==resultPins[mode],"known full output digest")
 _,e=l.Complete("query",first.LeaseEpoch,16,output);reject(e,"STALE_OR_EXPIRED_LEASE")
 done:=must(l.Complete("query",second.LeaseEpoch,17,output))
 req.ID="cancel";must(l.Submit(req,provider,raw));cancelled:=must(l.Claim("cancel",18,5))
 c=spawn(mode,object,0);defer c.cleanup();cancelRows:=[]json.RawMessage{}
 for i:=0;i<3;i++{cancelRows=append(cancelRows,c.read(g,i));if i<2{c.next()}}
 must(l.Cancel("cancel"));c.kill()
 _,e=l.Complete("cancel",cancelled.LeaseEpoch,19,output);reject(e,"STALE_OR_EXPIRED_LEASE")
 l=must(tm.OpenLocalLedger(root))
 job,ok:=l.Get("query");require(ok&&job.State==tm.JobComplete&&job.OutputSHA256==done.OutputSHA256,"completed reopen")
 job,ok=l.Get("cancel");require(ok&&job.State==tm.JobCancelled&&job.OutputSHA256=="","cancelled reopen")
 require(bytes.Equal(must(l.ReadObject(done.OutputSHA256)),output),"output bytes")
 for _,item:=range []struct{name string;data []byte}{{"suffix.json",enc(suffix)},{"queries.json",output},{"cancelled-prefix.json",enc(cancelRows)}}{
  require(durable(filepath.Join(dir,item.name),item.data,processOnly)==directoryStatus,"inconsistent publication scope")
 }
 report:=map[string]any{"status":"PASS","schema":"lineage-query-checkpoint-witness/v1","mode":mode,"source_sha256":graphPin,"checkpoint_sha256":pin,"result_sha256":digest(output),"first_epoch":first.LeaseEpoch,"recovered_epoch":second.LeaseEpoch,"prefix_queries":cut,"resumed_queries":len(suffix),"cancelled_queries":len(cancelRows),"journal_revision":l.Revision(),"controls":[]string{"changed_checkpoint_bytes","wrong_source","wrong_mode","wrong_job","stale_epoch","wrong_cursor","stale_completion","cancelled_completion"},"scope":"trusted parent; checkpoint between complete queries; no parent crash, distributed or power-loss qualification"}
 report["directory_sync"]=directoryStatus
 report["requested_process_only"]=processOnly
 report["strict_directory_sync_gate"]="PASS"
 if directoryStatus!="FILE_AND_DIRECTORY_SYNC"{report["strict_directory_sync_gate"]="HELD"}
 report["scope"]="trusted parent; between-query process interruption only; no parent crash, distributed or power-loss qualification"
 require(durable(filepath.Join(dir,"worker-receipt.json"),enc(report),processOnly)==directoryStatus,"receipt publication scope");fmt.Print(string(enc(report)))
}
func main(){
 switch {
 case len(os.Args)==5&&os.Args[1]=="stream":stream(os.Args[2],os.Args[3],must(strconv.Atoi(os.Args[4])))
 case len(os.Args)==5&&(os.Args[1]=="run"||os.Args[1]=="run-process-only"):run(os.Args[2],os.Args[3],os.Args[4],os.Args[1]=="run-process-only")
 default:os.Exit(2)
 }
}
