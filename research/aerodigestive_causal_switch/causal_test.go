package continuous
import("crypto/sha256";"encoding/binary";"encoding/json";"fmt";"math";"os";"path/filepath";"testing")
const pn=9600
const ps=4800
func pcmPhaseV1(x float64)int16{if math.IsNaN(x)||math.IsInf(x,0)||math.Abs(x)>=.99{panic("invalid sample")};return int16(math.Round(x*32767))}
func writePhaseV1(dir,name string,x []int16)(string,error){b:=make([]byte,44+2*len(x));copy(b,"RIFF");binary.LittleEndian.PutUint32(b[4:],uint32(len(b)-8));copy(b[8:],"WAVEfmt ");binary.LittleEndian.PutUint32(b[16:],16);binary.LittleEndian.PutUint16(b[20:],1);binary.LittleEndian.PutUint16(b[22:],1);binary.LittleEndian.PutUint32(b[24:],48000);binary.LittleEndian.PutUint32(b[28:],96000);binary.LittleEndian.PutUint16(b[32:],2);binary.LittleEndian.PutUint16(b[34:],16);copy(b[36:],"data");binary.LittleEndian.PutUint32(b[40:],uint32(2*len(x)));for i,v:=range x{binary.LittleEndian.PutUint16(b[44+2*i:],uint16(v))};return fmt.Sprintf("%x",sha256.Sum256(b)),os.WriteFile(filepath.Join(dir,name+".wav"),b,0644)}
func phaseHistV1(d,f,p float64)([]int16,[]int16,error){a,e:=NewResonator(.17,343);if e!=nil{return nil,nil,e};b,e:=NewResonator(.17+d,343);if e!=nil{return nil,nil,e};x,y:=make([]int16,pn),make([]int16,pn);for i:=0;i<pn;i++{h:=2*math.Pi*f*float64(i)/48000+p;s:=.35*math.Sin(h)+.1*math.Sin(2*h);u,e:=a.Step(s);if e!=nil{return nil,nil,e};v,e:=b.Step(s);if e!=nil{return nil,nil,e};x[i],y[i]=pcmPhaseV1(u),pcmPhaseV1(v)};return x,y,nil}
func bestPhaseV1(a,b []int16,budget int)int{k:=ps;score:=math.Abs(float64(int(b[k])-int(a[k-1])));for j:=ps+1;j<=ps+budget;j++{d:=math.Abs(float64(int(b[j])-int(a[j-1])));if d<score{score=d;k=j}};return k}

func streamingV2(d,f,phase float64,policy string,perturbAfter int)([]int16,int,error){
 a,e:=NewResonator(.17,343);if e!=nil{return nil,0,e};b,e:=NewResonator(.17+d,343);if e!=nil{return nil,0,e}
 out:=make([]int16,pn);var prevOld int16;priorStep:=0;chosen:=-1
 for i:=0;i<pn;i++{
  h:=2*math.Pi*f*float64(i)/48000+phase;s:=.35*math.Sin(h)+.1*math.Sin(2*h)
  if perturbAfter>=0&&i>perturbAfter{s+=.03*math.Sin(.17*float64(i))}
  u,e:=a.Step(s);if e!=nil{return nil,0,e};v,e:=b.Step(s);if e!=nil{return nil,0,e}
  x,y:=pcmPhaseV1(u),pcmPhaseV1(v)
  if i>=ps&&chosen<0{
   step:=int(math.Abs(float64(int(y)-int(prevOld))))
   take:=i==ps+48
   switch policy{case "immediate":take=true;case "threshold8":take=take||step<=8;case "threshold32":take=take||step<=32;case "turn":take=take||(i>ps&&step>priorStep);default:return nil,0,fmt.Errorf("unknown policy")}
   priorStep=step;if take{chosen=i}
  }
  if chosen>=0{out[i]=y}else{out[i]=x};prevOld=x
 }
 if chosen<ps||chosen>ps+48{return nil,0,fmt.Errorf("deadline")};return out,chosen,nil
}
func TestCausalSwitchV2(t *testing.T){dir:=os.Getenv("RDTE_OUT");if dir==""{dir=t.TempDir()};if e:=os.MkdirAll(dir,0755);e!=nil{t.Fatal(e)};rows:=[]map[string]any{}
 for di,d:=range []float64{.0001,.001,.01}{for fi,f:=range []float64{160,320,240}{for pi,p:=range []float64{0,math.Pi/2,math.Pi,3*math.Pi/2}{id:=fmt.Sprintf("d%d-f%d-p%d",di,fi,pi);a,b,e:=phaseHistV1(d,f,p);if e!=nil{t.Fatal(e)}
 save:=func(n string,x []int16)string{h,e:=writePhaseV1(dir,id+"-"+n,x);if e!=nil{t.Fatal(e)};return h};hashes:=map[string]string{"old":save("old",a),"target":save("target",b)};picks:=map[string]int{}
 k:=bestPhaseV1(a,b,48);picks["offline1ms"]=k;hashes["offline1ms"]=save("offline1ms",append(append([]int16{},a[:k]...),b[k:]...))
 for _,policy:=range []string{"immediate","threshold8","threshold32","turn"}{
  x,j,e:=streamingV2(d,f,p,policy,-1);if e!=nil{t.Fatal(e)}
  y,j2,e:=streamingV2(d,f,p,policy,-1);if e!=nil||j!=j2{t.Fatal("repeat")}
  z,changed,e:=streamingV2(d,f,p,policy,ps+24);if e!=nil{t.Fatal(e)}
  for i:=range x{if x[i]!=y[i]{t.Fatal("repeat bytes")};if i<=ps+24&&x[i]!=z[i]{t.Fatal("future perturbation changed prefix")};want:=a[i];if i>=j{want=b[i]};if x[i]!=want{t.Fatal("stream/reference history mismatch")}}
  if j<=ps+24&&j!=changed||j>ps+24&&changed<=ps+24{t.Fatal("future perturbation changed prior switch")}
  picks[policy]=j;hashes[policy]=save(policy,x)
 }
 rows=append(rows,map[string]any{"id":id,"length_delta_m":d,"frequency_hz":f,"phase_index":pi,"heldout":f==240,"picks":picks,"hashes":hashes,"future_perturbation_cutoff_sample":ps+24})
 }}}
 r:=map[string]any{"scope":"ACTUAL_DONOR_CAUSAL_BOUNDED_PRESENTATION_SWITCH_ONLY","rows":rows,"switch":ps,"rate":48000,"samples":pn,"limits":[]string{"Two prewarmed immutable resonator states; causal selector sees only current/past sample. Availability of target state before geometry event and physical energy are not established.","Offline oracle is noncausal comparator; thresholds chosen before execution, not perceptual limits."}};raw,e:=json.MarshalIndent(r,"","  ");if e!=nil{t.Fatal(e)};if e=os.WriteFile(filepath.Join(dir,"receipt.json"),raw,0644);e!=nil{t.Fatal(e)}}
