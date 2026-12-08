package stagedcrash

// Original public-safe standalone experiment. Not the maintained journal,
// not a production transaction protocol, and not a power-loss qualification.
import (
 "bufio"
 "crypto/sha256"
 "encoding/hex"
 "encoding/json"
 "fmt"
 "os"
 "os/exec"
 "path/filepath"
 "strings"
 "testing"
 "time"
)

type intent struct {
 Base string `json:"base"`
 Target string `json:"target"`
}
type snapshot struct {
 Revision int `json:"revision"`
 Refs []string `json:"refs"`
}
func digest(b []byte) string { h:=sha256.Sum256(b); return hex.EncodeToString(h[:]) }
func encoded(v any) []byte { b,e:=json.Marshal(v); if e!=nil { panic(e) }; return b }
func syncDir(p string) error { d,e:=os.Open(p); if e!=nil{return e}; defer d.Close();return d.Sync() }
func publish(p string,b []byte) error {
 d:=filepath.Dir(p)
 f,e:=os.CreateTemp(d,".stage-");if e!=nil{return e}
 name:=f.Name();defer os.Remove(name)
 _,e=f.Write(b);if e==nil{e=f.Sync()};ce:=f.Close();if e!=nil{return e};if ce!=nil{return ce}
 if e=os.Link(name,p);e!=nil{return e}
 return syncDir(d)
}
func read(p string) ([]byte,error) {
 s,e:=os.Lstat(p);if e!=nil{return nil,e}
 if !s.Mode().IsRegular()||s.Size()>4096||s.Size()==0{return nil,fmt.Errorf("nonregular or unbounded %s",p)}
 return os.ReadFile(p)
}
func validHash(h string) bool { b,e:=hex.DecodeString(h);return e==nil&&len(b)==32&&hex.EncodeToString(b)==h }
func object(root,h string) error {
 if !validHash(h){return fmt.Errorf("invalid hash")}
 b,e:=read(filepath.Join(root,"objects",h));if e!=nil{return e}
 if digest(b)!=h{return fmt.Errorf("object digest mismatch")}
 return nil
}
func fixture(t *testing.T,root string) string {
 t.Helper()
 if e:=os.Mkdir(filepath.Join(root,"objects"),0700);e!=nil{t.Fatal(e)}
 b:=[]byte("existing")
 h:=digest(b)
 if e:=publish(filepath.Join(root,"objects",h),b);e!=nil{t.Fatal(e)}
 if e:=publish(filepath.Join(root,"rev1.json"),encoded(snapshot{1,[]string{h}}));e!=nil{t.Fatal(e)}
 return h
}
func expected(base snapshot,target string) snapshot {
 refs:=append([]string{},base.Refs...)
 for _,h:=range refs{if h==target{return snapshot{2,refs}}}
 return snapshot{2,append(refs,target)}
}
func snap(root,name string,rev int) (snapshot,[]byte,error) {
 var s snapshot
 b,e:=read(filepath.Join(root,name));if e!=nil{return s,nil,e}
 if e=json.Unmarshal(b,&s);e!=nil{return s,nil,e}
 if s.Revision!=rev||len(s.Refs)<1||len(s.Refs)>2||string(encoded(s))!=string(b){return s,nil,fmt.Errorf("invalid snapshot")}
 for _,h:=range s.Refs{if e=object(root,h);e!=nil{return s,nil,e}}
 return s,b,nil
}
func classify(root string) (string,error) {
 old,b,e:=snap(root,"rev1.json",1);if e!=nil{return "",e}
 next,nb,ne:=snap(root,"rev2.json",2)
 if ne!=nil&&!os.IsNotExist(ne){return "",ne}
 // Missing referenced object is not absence of the snapshot.
 if _,e=os.Lstat(filepath.Join(root,"rev2.json"));e==nil&&ne!=nil{return "",ne}
 raw,ie:=read(filepath.Join(root,"intent.json"))
 if os.IsNotExist(ie){
  if ne==nil {
   if len(next.Refs)<len(old.Refs)||next.Refs[0]!=old.Refs[0]{return "",fmt.Errorf("lineage mismatch")}
   return "COMMITTED_CLEAN",nil
  }
  return "OLD_CLEAN",nil
 }
 if ie!=nil{return "",ie}
 var in intent
 if e=json.Unmarshal(raw,&in);e!=nil||string(encoded(in))!=string(raw)||in.Base!=digest(b)||!validHash(in.Target){return "",fmt.Errorf("invalid intent")}
 if ne==nil{
  if string(nb)!=string(encoded(expected(old,in.Target))){return "",fmt.Errorf("intent/snapshot mismatch")}
  return "COMMITTED_INTENT",nil
 }
 for _,h:=range old.Refs{if h==in.Target{return "OLD_SHARED",nil}}
 e=object(root,in.Target)
 if os.IsNotExist(e){return "OLD_INTENT_ONLY",nil}
 if e!=nil{return "",e}
 return "OLD_UNREFERENCED",nil
}
func pauseAt(stage string) {
 if os.Getenv("CHECKPOINT")==stage{
  fmt.Println("checkpoint:"+stage)
  // Stay alive so the parent performs a real process kill.
  for {time.Sleep(time.Second)}
 }
}
func TestChild(t *testing.T) {
 if os.Getenv("STAGED_CHILD")!="1"{return}
 root:=os.Getenv("ROOT")
 old,b,e:=snap(root,"rev1.json",1);if e!=nil{t.Fatal(e)}
 value:=[]byte(os.Getenv("VALUE"));h:=digest(value)
 if e=publish(filepath.Join(root,"intent.json"),encoded(intent{digest(b),h}));e!=nil{t.Fatal(e)}
 pauseAt("intent")
 if e=object(root,h);os.IsNotExist(e){e=publish(filepath.Join(root,"objects",h),value)}
 if e!=nil{t.Fatal(e)}
 pauseAt("object")
 if e=publish(filepath.Join(root,"rev2.json"),encoded(expected(old,h)));e!=nil{t.Fatal(e)}
 pauseAt("snapshot")
 if e=os.Remove(filepath.Join(root,"intent.json"));e!=nil{t.Fatal(e)}
 if e=syncDir(root);e!=nil{t.Fatal(e)}
 pauseAt("clean")
}
func TestKillCheckpoints(t *testing.T) {
 for _,value:=range []string{"new-value","existing"}{
  for _,stage:=range []string{"intent","object","snapshot","clean"}{
   t.Run(value+"/"+stage,func(t *testing.T){
    root:=t.TempDir();old:=fixture(t,root)
    cmd:=exec.Command(os.Args[0],"-test.run=^TestChild$")
    cmd.Env=append(os.Environ(),"STAGED_CHILD=1","ROOT="+root,"VALUE="+value,"CHECKPOINT="+stage)
    pipe,e:=cmd.StdoutPipe();if e!=nil{t.Fatal(e)}
    cmd.Stderr=os.Stderr
    if e=cmd.Start();e!=nil{t.Fatal(e)}
    reached:=make(chan bool,1)
    go func(){s:=bufio.NewScanner(pipe);for s.Scan(){if s.Text()=="checkpoint:"+stage{reached<-true;return}};reached<-false}()
    select{
    case ok:=<-reached:if !ok{_ = cmd.Process.Kill();_ = cmd.Wait();t.Fatal("child did not reach checkpoint")}
    case <-time.After(15*time.Second):_ = cmd.Process.Kill();_ = cmd.Wait();t.Fatal("checkpoint timeout")
    }
    pid:=cmd.Process.Pid
    if e=cmd.Process.Kill();e!=nil{t.Fatal(e)}
    if e=cmd.Wait();e==nil{t.Fatal("expected killed process")}
    got,e:=classify(root);if e!=nil{t.Fatal(e)}
    want:=map[string]string{"intent":"OLD_INTENT_ONLY","object":"OLD_UNREFERENCED","snapshot":"COMMITTED_INTENT","clean":"COMMITTED_CLEAN"}[stage]
    if value=="existing"&&(stage=="intent"||stage=="object"){want="OLD_SHARED"}
    if got!=want{t.Fatalf("got %s want %s",got,want)}
    if e=object(root,old);e!=nil{t.Fatal(e)}
    if stage=="snapshot"||stage=="clean"{if e=object(root,digest([]byte(value)));e!=nil{t.Fatal(e)}}
    // Recovery classification is read-only and repeatable.
    before,e:=os.ReadDir(filepath.Join(root,"objects"));if e!=nil{t.Fatal(e)}
    again,e:=classify(root);if e!=nil||again!=got{t.Fatalf("repeat %s %v",again,e)}
    after,e:=os.ReadDir(filepath.Join(root,"objects"));if e!=nil||len(before)!=len(after){t.Fatal("custody changed")}
    t.Logf("pid=%d actual kill=%v stage=%s value=%s classification=%s objects=%d",pid,cmd.ProcessState,stage,value,got,len(after))
   })
  }
 }
}
func TestNegativeControls(t *testing.T){
 for _,kind:=range []string{"wrong-base","invalid-hash","corrupt-target","missing-referenced","wrong-lineage"}{
  t.Run(kind,func(t *testing.T){
   root:=t.TempDir();old:=fixture(t,root);base,b,e:=snap(root,"rev1.json",1);if e!=nil{t.Fatal(e)}
   h:=digest([]byte("next"));in:=intent{digest(b),h}
   switch kind{
   case "wrong-base":in.Base=strings.Repeat("0",64)
   case "invalid-hash":in.Target="../escape"
   case "corrupt-target":if e=publish(filepath.Join(root,"objects",h),[]byte("wrong"));e!=nil{t.Fatal(e)}
   case "missing-referenced":if e=publish(filepath.Join(root,"rev2.json"),encoded(expected(base,h)));e!=nil{t.Fatal(e)}
   case "wrong-lineage":if e=publish(filepath.Join(root,"rev2.json"),encoded(snapshot{2,[]string{old}}));e!=nil{t.Fatal(e)}
   }
   if e=publish(filepath.Join(root,"intent.json"),encoded(in));e!=nil{t.Fatal(e)}
   if got,e:=classify(root);e==nil{t.Fatalf("unexpected %s",got)}else{t.Logf("fail closed: %v",e)}
  })
 }
}
