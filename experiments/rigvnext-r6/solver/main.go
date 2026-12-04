// Isolated native-ready solver candidate. R5 core is the only Go frame evaluator.
// Gonum supplies SVD; the bounded chart and line search are deliberately small.
package main
import("encoding/json";"fmt";"io";"math";"os";"sort";"gonum.org/v1/gonum/mat";"oneirifact-rigvnext/core")
type Input struct {Source core.Rig `json:"source"`; Pose core.Pose `json:"pose"`; Method string `json:"method"`}
type varJoint struct {j core.Joint; start int; n int}
type Chart struct {in Input; joints []varJoint; lower,upper,zero []float64}
type Output struct {Status string `json:"status"`; Pose core.Pose `json:"pose"`; Evaluation core.Result `json:"evaluation"`; Steps int `json:"steps"`; Rank int `json:"rank"`; Variables int `json:"variables"`; Evaluations int `json:"evaluations"`; Objective float64 `json:"objective"`}
func newChart(in Input)(*Chart,error){
 if _,err:=core.Evaluate(in.Source,in.Pose);err!=nil{return nil,err}
 if len(in.Source.Constraints)==0{return nil,fmt.Errorf("no constraints")}
 c:=&Chart{in:in};js:=append([]core.Joint(nil),in.Source.Joints...);sort.Slice(js,func(i,j int)bool{return js[i].ID<js[j].ID})
 for _,j:=range js{n:=0;lo,hi,z:=[]float64{},[]float64{},[]float64{};switch j.Kind{
 case "revolute","prismatic":n=1;lo=[]float64{j.Min};hi=[]float64{j.Max};z=[]float64{in.Pose.Coordinates[j.ID][0]}
 case "spherical":n=3;lo=[]float64{-1.2,-1.2,-1.2};hi=[]float64{1.2,1.2,1.2};z=make([]float64,3)
 case "free":n=6;lo=[]float64{-.4,-.4,-.4,-1.2,-1.2,-1.2};hi=[]float64{.4,.4,.4,1.2,1.2,1.2};z=make([]float64,6)}
 if n>0{c.joints=append(c.joints,varJoint{j,len(c.zero),n});c.lower=append(c.lower,lo...);c.upper=append(c.upper,hi...);c.zero=append(c.zero,z...)}
 };if len(c.zero)==0||len(c.zero)>96{return nil,fmt.Errorf("bounded solver profile requires 1..96 chart coordinates (not rig limit)")};return c,nil
}
func exp(x []float64)core.Quat{t:=math.Hypot(math.Hypot(x[0],x[1]),x[2]);if t<1e-14{return core.Quat{1,x[0]/2,x[1]/2,x[2]/2}};s:=math.Sin(t/2)/t;return core.Quat{math.Cos(t/2),x[0]*s,x[1]*s,x[2]*s}}
func qprod(a,b core.Quat)core.Quat{return (core.Frame{Q:a}).Then(core.Frame{Q:b}).Q}
func (c *Chart) pose(x []float64)core.Pose{p:=core.Pose{SourceRevision:c.in.Pose.SourceRevision,Coordinates:map[string][]float64{}}
 for _,v:=range c.joints{z:=x[v.start:v.start+v.n];old:=c.in.Pose.Coordinates[v.j.ID];switch v.j.Kind{case "revolute","prismatic":p.Coordinates[v.j.ID]=[]float64{z[0]};case "spherical":q:=qprod(core.Quat{old[0],old[1],old[2],old[3]},exp(z));p.Coordinates[v.j.ID]=[]float64{q[0],q[1],q[2],q[3]};case "free":q:=qprod(core.Quat{old[3],old[4],old[5],old[6]},exp(z[3:]));p.Coordinates[v.j.ID]=[]float64{old[0]+z[0],old[1]+z[1],old[2]+z[2],q[0],q[1],q[2],q[3]}}};return p}
func rv(q core.Quat)[]float64{if q[0]<0{for i:=range q{q[i] = -q[i]}};s:=math.Hypot(math.Hypot(q[1],q[2]),q[3]);a:=2.;if s>1e-14{a=2*math.Atan2(s,q[0])/s};return []float64{a*q[1],a*q[2],a*q[3]}}
func (c *Chart) residual(x []float64)([]float64,core.Pose,core.Result,error){p:=c.pose(x);e,err:=core.Evaluate(c.in.Source,p);if err!=nil{return nil,p,e,err};f:=map[string]core.Frame{};for _,v:=range e.Frames{f[v.ID]=v.Posed}
 r:=[]float64{};for _,k:=range c.in.Source.Constraints{a,b:=f[k.A].Then(k.LocalA),f[k.B].Then(k.LocalB);for j:=0;j<3;j++{r=append(r,(a.T[j]-b.T[j])/.1)};if k.Kind=="frame"{r=append(r,rv(b.Inverse().Then(a).Q)...)}}
 return r,p,e,nil}
func norm2(r []float64)float64{s:=0.;for _,v:=range r{s+=v*v};return s}
func clone(x []float64)[]float64{return append([]float64(nil),x...)}
func clip(v,a,b float64)float64{return math.Max(a,math.Min(b,v))}
func (c *Chart) solve()(Output,error){
 x:=clone(c.zero);r,p,e,err:=c.residual(x);if err!=nil{return Output{},err};calls:=1;rank:=0;steps:=0;damp:=1e-6
 if c.in.Method!="svd"&&c.in.Method!="damped"{return Output{},fmt.Errorf("unknown method")}
 for steps=0;steps<60&&!e.Accepted;steps++{
  n,m:=len(x),len(r);J:=mat.NewDense(m,n,nil)
  for j:=0;j<n;j++{a,b:=clone(x),clone(x);a[j]=clip(x[j]+1e-6,c.lower[j],c.upper[j]);b[j]=clip(x[j]-1e-6,c.lower[j],c.upper[j]);den:=a[j]-b[j];if den==0{continue};ra,_,_,er:=c.residual(a);if er!=nil{return Output{},er};rb,_,_,er:=c.residual(b);if er!=nil{return Output{},er};calls+=2;for i:=0;i<m;i++{J.Set(i,j,(ra[i]-rb[i])/den)}}
  var sv mat.SVD;if !sv.Factorize(J,mat.SVDThin){break};s:=sv.Values(nil);rank=sv.Rank(1e-9);if rank==0{break}
  var u,v mat.Dense;sv.UTo(&u);sv.VTo(&v);delta:=make([]float64,n)
  for k:=0;k<rank;k++{a:=0.;for i:=0;i<m;i++{a-=u.At(i,k)*r[i]};gain:=1/s[k];if c.in.Method=="damped"{gain=s[k]/(s[k]*s[k]+damp)};for j:=0;j<n;j++{delta[j]+=v.At(j,k)*a*gain}}
  maxd:=0.;for _,z:=range delta{maxd=math.Max(maxd,math.Abs(z))};if maxd>.35{for i:=range delta{delta[i]*=.35/maxd}}
  accepted:=false;for t:=1.;t>=1./1024;t/=2{z:=clone(x);for j:=range z{z[j]=clip(x[j]+t*delta[j],c.lower[j],c.upper[j])};rr,pp,ee,er:=c.residual(z);calls++;if er!=nil{return Output{},er};if ee.Accepted||norm2(rr)<norm2(r){x,r,p,e=z,rr,pp,ee;accepted=true;break}}
  if !accepted{if c.in.Method=="damped"&&damp<1{damp*=10;continue};break};damp=math.Max(1e-12,damp/3)
 }
 status:="HELD_UNSOLVED";if e.Accepted{status="ACCEPTED"};return Output{status,p,e,steps,rank,len(x),calls,norm2(r)},nil
}
func main(){if len(os.Args)!=2{fmt.Fprintln(os.Stderr,"usage: solve input.json");os.Exit(2)};f,err:=os.Open(os.Args[1]);if err!=nil{panic(err)};defer f.Close();var in Input;d:=json.NewDecoder(f);d.DisallowUnknownFields();if err=d.Decode(&in);err!=nil{fmt.Fprintln(os.Stderr,err);os.Exit(2)};var tail any;if d.Decode(&tail)!=io.EOF{os.Exit(2)};c,err:=newChart(in);if err!=nil{fmt.Fprintln(os.Stderr,err);os.Exit(2)};out,err:=c.solve();if err!=nil{fmt.Fprintln(os.Stderr,err);os.Exit(2)};if err=json.NewEncoder(os.Stdout).Encode(out);err!=nil{os.Exit(2)};if out.Status!="ACCEPTED"{os.Exit(3)}}
