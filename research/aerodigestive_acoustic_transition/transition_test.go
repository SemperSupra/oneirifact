package continuous
import(
 "crypto/sha256"
 "encoding/binary"
 "encoding/json"
 "fmt"
 "math"
 "os"
 "path/filepath"
 "testing"
)
const count=9600
const switchAt=4800
func waveV1(x []float64)([]byte,error){
 b:=make([]byte,44+2*len(x));copy(b,"RIFF");binary.LittleEndian.PutUint32(b[4:],uint32(len(b)-8));copy(b[8:],"WAVEfmt ");binary.LittleEndian.PutUint32(b[16:],16);binary.LittleEndian.PutUint16(b[20:],1);binary.LittleEndian.PutUint16(b[22:],1);binary.LittleEndian.PutUint32(b[24:],48000);binary.LittleEndian.PutUint32(b[28:],96000);binary.LittleEndian.PutUint16(b[32:],2);binary.LittleEndian.PutUint16(b[34:],16);copy(b[36:],"data");binary.LittleEndian.PutUint32(b[40:],uint32(2*len(x)))
 for i,v:=range x{if math.IsNaN(v)||math.IsInf(v,0)||math.Abs(v)>=.99{return nil,fmt.Errorf("headroom at %d",i)};binary.LittleEndian.PutUint16(b[44+2*i:],uint16(int16(math.Round(v*32767))))}
 return b,nil
}
func historiesV1(delta,hz float64)([]float64,[]float64,[]float64,error){
 a,e:=NewResonator(.17,343);if e!=nil{return nil,nil,nil,e};b,e:=NewResonator(.17+delta,343);if e!=nil{return nil,nil,nil,e};cold,e:=NewResonator(.17+delta,343);if e!=nil{return nil,nil,nil,e}
 x,y,z:=make([]float64,count),make([]float64,count),make([]float64,count)
 for i:=0;i<count;i++{t:=float64(i)/48000;s:=.35*math.Sin(2*math.Pi*hz*t)+.1*math.Sin(4*math.Pi*hz*t)
  if x[i],e=a.Step(s);e!=nil{return nil,nil,nil,e};if y[i],e=b.Step(s);e!=nil{return nil,nil,nil,e}
  if i<switchAt{z[i]=x[i]}else{if z[i],e=cold.Step(s);e!=nil{return nil,nil,nil,e}}
 }
 return x,y,z,nil
}
func fadeV1(x,y []float64,n int)[]float64{
 o:=make([]float64,len(x));for i:=range o{if i<switchAt{o[i]=x[i];continue};if n==0||i>=switchAt+n{o[i]=y[i];continue};w:=.5-.5*math.Cos(math.Pi*float64(i-switchAt)/float64(n));o[i]=(1-w)*x[i]+w*y[i]};return o
}
func TestDynamicTransitionV1(t *testing.T){
 dir:=os.Getenv("RDTE_OUT");if dir==""{dir=t.TempDir()};if e:=os.MkdirAll(dir,0755);e!=nil{t.Fatal(e)}
 save:=func(n string,x []float64)string{b,e:=waveV1(x);if e!=nil{t.Fatal(e)};if e=os.WriteFile(filepath.Join(dir,n+".wav"),b,0644);e!=nil{t.Fatal(e)};return fmt.Sprintf("%x",sha256.Sum256(b))}
 var rows []map[string]any
 for di,d:=range []float64{.0001,.001,.01}{for hi,hz:=range []float64{160,320}{
  prefix:=fmt.Sprintf("d%d-f%d",di,hi);a,b,c,e:=historiesV1(d,hz);if e!=nil{t.Fatal(e)}
  a2,b2,c2,e:=historiesV1(d,hz);if e!=nil{t.Fatal(e)}
  for i:=range a{if a[i]!=a2[i]||b[i]!=b2[i]||c[i]!=c2[i]{t.Fatal("repeat history differs")}}
  sa,sb,sc:=save(prefix+"-old",a),save(prefix+"-target",b),save(prefix+"-reset",c)
  if sa==sb{t.Fatal("sampled length perturbation dead zone")}
  hard:=fadeV1(a,b,0);sh:=save(prefix+"-hard",hard)
  for _,ms:=range []int{0,5,20}{n:=ms*48;v:=fadeV1(a,b,n);sf:=save(fmt.Sprintf("%s-fade%d",prefix,ms),v)
   if ms==0&&sf!=sh{t.Fatal("zero fade != warm hard")}
   for i:=0;i<switchAt;i++{if v[i]!=a[i]{t.Fatal("prefix drift")}};for i:=switchAt+n;i<count;i++{if v[i]!=b[i]{t.Fatal("suffix drift")}}
   rows=append(rows,map[string]any{"prefix":prefix,"delta_m":d,"source_hz":hz,"fade_ms":ms,"old_sha":sa,"target_sha":sb,"reset_sha":sc,"hard_sha":sh,"fade_sha":sf})
  }
 }}
 a,b,_,e:=historiesV1(0,160);if e!=nil{t.Fatal(e)};for i:=range a{if a[i]!=b[i]{t.Fatal("same geometry warm states differ")}}
 v:=fadeV1(a,b,960);for i:=range a{if math.Abs(a[i]-v[i])>1e-15{t.Fatal("same geometry crossfade changed output")}}
 if _,e:=NewResonator(math.NaN(),343);e==nil{t.Fatal("NaN accepted")}
 r:=map[string]any{"scope":"ACTUAL_IMMUTABLE_DONOR_TRANSITION_PRESENTATION_ONLY","rows":rows,"switch_sample":switchAt,"samples":count,"rate":48000,"limits":[]string{"Warm parallel resonators and blending are a presentation candidate, not physical moving-boundary propagation, work conservation or calibrated phonation.","No claim that smoothing wins at every frequency or geometry."}};bts,e:=json.MarshalIndent(r,"","  ");if e!=nil{t.Fatal(e)};if e=os.WriteFile(filepath.Join(dir,"receipt.json"),bts,0644);e!=nil{t.Fatal(e)}
}
