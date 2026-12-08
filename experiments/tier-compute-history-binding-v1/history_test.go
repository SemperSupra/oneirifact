package historybinding

import (
 "crypto/sha256"
 "encoding/hex"
 "encoding/json"
 "fmt"
 "os"
 "path/filepath"
 "testing"
)

const maxHistory = 8
type frame struct { Revision int; Parent string; Refs []string }
type intent struct { Base, Object, Target string }
func hash(b []byte) string { h:=sha256.Sum256(b); return hex.EncodeToString(h[:]) }
func raw(v any) []byte { b,e:=json.Marshal(v); if e!=nil {panic(e)}; return b }
func valid(h string) bool { b,e:=hex.DecodeString(h); return e==nil && len(b)==32 && hex.EncodeToString(b)==h }
func path(root string,n int) string {return filepath.Join(root,fmt.Sprintf("rev%d.json",n))}
func publish(p string,b []byte) error {
 f,e:=os.CreateTemp(filepath.Dir(p),".stage-"); if e!=nil{return e}
 name:=f.Name(); defer os.Remove(name)
 _,e=f.Write(b); if e==nil {e=f.Sync()}; ce:=f.Close()
 if e!=nil{return e}; if ce!=nil{return ce}
 if e=os.Link(name,p); e!=nil{return e}
 d,e:=os.Open(filepath.Dir(p)); if e!=nil{return e}; defer d.Close();return d.Sync()
}
func read(p string) ([]byte,error) {
 s,e:=os.Lstat(p);if e!=nil{return nil,e}
 if !s.Mode().IsRegular()||s.Size()<1||s.Size()>4096{return nil,fmt.Errorf("file bound")}
 return os.ReadFile(p)
}
func object(root,h string) error {
 if !valid(h){return fmt.Errorf("hash syntax")}
 b,e:=read(filepath.Join(root,"objects",h));if e!=nil{return e}
 if hash(b)!=h{return fmt.Errorf("object identity")};return nil
}
func load(root string,n int,parent string)(frame,string,error) {
 var f frame
 b,e:=read(path(root,n));if e!=nil{return f,"",e}
 if e=json.Unmarshal(b,&f);e!=nil{return f,"",e}
 if string(raw(f))!=string(b)||f.Revision!=n||f.Parent!=parent||len(f.Refs)<1||len(f.Refs)>4{return f,"",fmt.Errorf("frame identity")}
 seen:=map[string]bool{}
 for _,h:=range f.Refs {if seen[h]{return f,"",fmt.Errorf("duplicate reference")};seen[h]=true;if e=object(root,h);e!=nil{return f,"",e}}
 return f,hash(b),nil
}
// Pin and count are externally supplied test parameters, NOT an authenticated production anchor.
func inspect(root string,count int,pin string,in intent)(string,error) {
 if count<1||count>=maxHistory||!valid(pin)||!valid(in.Object)||!valid(in.Target)||in.Base!=pin{return "",fmt.Errorf("anchor/intent bound")}
 union:=map[string]bool{};parent:=""
 for n:=1;n<=count;n++ {f,h,e:=load(root,n,parent);if e!=nil{return "",e};parent=h;for _,r:=range f.Refs{union[r]=true}}
 if parent!=pin{return "",fmt.Errorf("anchored history changed")}
 // This fixture allows exactly one pending successor, not arbitrary future revisions.
 entries,e:=os.ReadDir(root);if e!=nil{return "",e}
 for _,entry:=range entries{
  if entry.Name()=="objects"{continue}
  admitted:=false
  for n:=1;n<=count+1;n++ {if entry.Name()==filepath.Base(path(root,n)){admitted=true;break}}
  if !admitted{return "",fmt.Errorf("unexpected publication entry")}
 }
 if _,e=os.Lstat(path(root,count+1));e==nil{
  f,h,e:=load(root,count+1,pin);if e!=nil{return "",e}
  if h!=in.Target{return "",fmt.Errorf("target snapshot mismatch")}
  included:=false;for _,r:=range f.Refs{if r==in.Object{included=true}}
  if !included{return "",fmt.Errorf("intent object missing")}
  return "COMMITTED_EXACT",nil
 }else if !os.IsNotExist(e){return "",e}
 if union[in.Object]{return "HISTORICALLY_REFERENCED",nil}
 e=object(root,in.Object);if os.IsNotExist(e){return "INTENT_ONLY",nil};if e!=nil{return "",e}
 return "UNREFERENCED_CANDIDATE",nil
}
func put(t *testing.T,p string,b []byte){t.Helper();if e:=publish(p,b);e!=nil{t.Fatal(e)}}
func setup(t *testing.T)(string,string,string,string){
 t.Helper();r:=t.TempDir();if e:=os.Mkdir(filepath.Join(r,"objects"),0700);e!=nil{t.Fatal(e)}
 a,b:=hash([]byte("historical")),hash([]byte("current"))
 put(t,filepath.Join(r,"objects",a),[]byte("historical"));put(t,filepath.Join(r,"objects",b),[]byte("current"))
 one:=raw(frame{1,"",[]string{a}});put(t,path(r,1),one)
 two:=raw(frame{2,hash(one),[]string{b}});put(t,path(r,2),two)
 return r,a,b,hash(two)
}
func TestHistoryAndTarget(t *testing.T){
 for _,c:=range []string{"historical-only","new-missing","new-published","exact-target","substituted-target","wrong-parent","deleted-history","altered-history","duplicate-ref","bad-object","future-suffix","wrong-anchor","oversized-count","target-excludes-object"}{
  t.Run(c,func(t *testing.T){
   r,a,b,p:=setup(t);v:=[]byte("new");h:=hash(v)
   if c=="historical-only"{h=a}
   target:=raw(frame{3,p,[]string{b,h}})
   in:=intent{p,h,hash(target)};want:="";bad:=false
   switch c {
   case "historical-only":want="HISTORICALLY_REFERENCED"
   case "new-missing":want="INTENT_ONLY"
   case "new-published":put(t,filepath.Join(r,"objects",h),v);want="UNREFERENCED_CANDIDATE"
   case "exact-target":put(t,filepath.Join(r,"objects",h),v);put(t,path(r,3),target);want="COMMITTED_EXACT"
   case "substituted-target":put(t,filepath.Join(r,"objects",h),v);put(t,path(r,3),raw(frame{3,p,[]string{h,b}}));bad=true
   case "wrong-parent":put(t,filepath.Join(r,"objects",h),v);put(t,path(r,3),raw(frame{3,a,[]string{b,h}}));bad=true
   case "deleted-history":if e:=os.Remove(path(r,1));e!=nil{t.Fatal(e)};bad=true
   case "altered-history":if e:=os.WriteFile(path(r,1),raw(frame{1,"",[]string{b}}),0600);e!=nil{t.Fatal(e)};bad=true
   case "duplicate-ref":put(t,filepath.Join(r,"objects",h),v);z:=raw(frame{3,p,[]string{h,h}});in.Target=hash(z);put(t,path(r,3),z);bad=true
   case "bad-object":put(t,filepath.Join(r,"objects",h),[]byte("wrong"));bad=true
   case "future-suffix":put(t,path(r,4),target);bad=true
   case "wrong-anchor":p=a;in.Base=a;bad=true
   case "oversized-count":bad=true
   case "target-excludes-object":z:=raw(frame{3,p,[]string{b}});in.Target=hash(z);put(t,path(r,3),z);bad=true
   }
   count:=2;if c=="oversized-count"{count=maxHistory}
   got,e:=inspect(r,count,p,in)
   if bad {if e==nil{t.Fatalf("accepted %s",got)};t.Logf("rejected: %v",e)} else {if e!=nil||got!=want{t.Fatalf("got %s %v want %s",got,e,want)};t.Log(got)}
   if e=object(r,a);e!=nil{t.Fatal("historical object changed",e)}
  })
 }
}
