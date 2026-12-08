// Original public-safe diagnostic of single-opener job-budget custody.
package provider

import (
 "bytes"
 "crypto/sha256"
 "encoding/hex"
 "fmt"
 "os"
 "path/filepath"
 "testing"

 tm "github.com/SemperSupra/oneirifact/experiments/tier-matrix"
)

func sbDigest(b []byte) string { h:=sha256.Sum256(b); return hex.EncodeToString(h[:]) }
func sbCount(t *testing.T, root string) (int,int64) {
 t.Helper()
 ents,err:=os.ReadDir(filepath.Join(root,"objects"));if err!=nil{t.Fatal(err)}
 var size int64
 for _,e:=range ents {
  i,err:=e.Info();if err!=nil{t.Fatal(err)}
  if !i.Mode().IsRegular()||len(e.Name())!=64{t.Fatalf("unexpected object %s",e.Name())}
  size+=i.Size()
 }
 return len(ents),size
}

func TestSubmitBudgetCustody(t *testing.T) {
 root:=t.TempDir()
 l,err:=tm.OpenLocalLedger(root);if err!=nil{t.Fatal(err)}
 source:=[]byte("[2,4,8]")
 candidates:=[]tm.Candidate{{ID:"local-sum",Tier:tm.StudioFull,Location:"local",Qualified:true,Probed:true,Operations:[]string{"sum"},CapacityUnits:64}}
 submit:=func(id string,b []byte)(tm.LocalJob,error){
  return l.Submit(tm.Request{ID:id,Operation:"sum",SourceSHA256:sbDigest(b),Units:3,Entitled:true,Rights:true,LocalOnly:true},candidates,b)
 }
 for i:=0;i<128;i++{
  id:=fmt.Sprintf("job-%03d",i)
  if _,err:=submit(id,source);err!=nil{t.Fatalf("accepted slot %d: %v",i,err)}
 }
 if l.Revision()!=128{t.Fatal("unexpected filled revision")}
 n,b:=sbCount(t,root);if n!=1||b!=int64(len(source)){t.Fatalf("initial dedup %d/%d",n,b)}
 if _,err:=submit("job-000",source);err!=nil||l.Revision()!=128{t.Fatalf("idempotent accepted replay %v",err)}
 rejected:=func(id string,value []byte){
  t.Helper()
  if _,err:=submit(id,value);err==nil||err.Error()!="JOURNAL_BUDGET_EXCEEDED"{t.Fatalf("unexpected budget rejection %v",err)}
  if _,ok:=l.Get(id);ok||l.Revision()!=128{t.Fatal("rejected submit changed authority")}
 }
 first:=[]byte("[1000,4,8]")
 rejected("overflow",first)
 n1,b1:=sbCount(t,root)
 for i:=0;i<4;i++{rejected("overflow",first)}
 n2,b2:=sbCount(t,root)
 if n2!=n1||b2!=b1{t.Fatal("same rejected payload grew storage")}
 var distinctBytes int64
 for i:=0;i<8;i++{
  v:=[]byte(fmt.Sprintf("[%d,4,8]",2000+i))
  distinctBytes+=int64(len(v))
  rejected(fmt.Sprintf("overflow-%d",i),v)
 }
 n3,b3:=sbCount(t,root)
 // Explicitly classify the observed outcome, without treating a custody gap as product acceptance.
 if n1==n&&b1==b&&n3==n&&b3==b{
  t.Log("CUSTODY_PASS no orphan objects created")
 }else if n1==n+1&&b1==b+int64(len(first))&&n3==n+9&&b3==b+int64(len(first))+distinctBytes{
  t.Logf("CUSTODY_RED first_rejected_bytes=%d same_retry_delta=0 distinct_delta=%d distinct_bytes=%d orphan_count=%d orphan_bytes=%d",b1-b,n3-n2,b3-b2,n3-n,b3-b)
 }else{t.Fatalf("unclassified storage delta %d/%d %d/%d %d/%d",n,b,n1,b1,n3,b3)}
 l,err=tm.OpenLocalLedger(root);if err!=nil||l.Revision()!=128{t.Fatalf("reopen %v",err)}
 for i:=0;i<128;i++{
  id:=fmt.Sprintf("job-%03d",i);j,ok:=l.Get(id)
  if !ok||j.State!=tm.JobQueued||j.SourceSHA256!=sbDigest(source){t.Fatalf("accepted job changed %s %+v",id,j)}
 }
 for i:=0;i<8;i++{if _,ok:=l.Get(fmt.Sprintf("overflow-%d",i));ok{t.Fatal("rejected job persisted")}}
 if _,ok:=l.Get("overflow");ok{t.Fatal("overflow persisted")}
 stored,err:=l.ReadObject(sbDigest(source));if err!=nil||!bytes.Equal(stored,source){t.Fatalf("source custody %v",err)}
 if _,err:=submit("job-000",source);err!=nil||l.Revision()!=128{t.Fatalf("reopened idempotent replay %v",err)}
 n4,b4:=sbCount(t,root);if n4!=n3||b4!=b3{t.Fatal("replay storage growth")}
 t.Logf("AUTHORITY_PASS revision=128 jobs=128 source=%s objects=%d bytes=%d",sbDigest(source),n4,b4)
}
