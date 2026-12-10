// Package core is an original shared vNext articulation candidate, not Foundry integration.
// All transforms map local coordinates into parent coordinates; SI metres and radians,
// unit quaternion [w,x,y,z]. Joint motion is postmultiplied after the authored rest frame.
package core

import (
 "crypto/sha256"
 "encoding/hex"
 "encoding/json"
 "fmt"
 "math"
 "regexp"
 "sort"
)
type Vec [3]float64
type Quat [4]float64
type Frame struct { T Vec `json:"t_m"`; Q Quat `json:"q_wxyz"` }
type Joint struct {
 ID string `json:"id"`
 Parent string `json:"parent,omitempty"`
 Kind string `json:"kind"`
 Rest Frame `json:"rest"`
 Axis Vec `json:"axis"`
 Min float64 `json:"min"`
 Max float64 `json:"max"`
}
type Constraint struct {
 ID string `json:"id"`
 Kind string `json:"kind"`
 A string `json:"a"`
 B string `json:"b"`
 LocalA Frame `json:"local_a"`
 LocalB Frame `json:"local_b"`
 PositionTol float64 `json:"position_tol_m"`
 AngleTol float64 `json:"angle_tol_rad"`
}
type Rig struct { Schema string `json:"schema"`; Joints []Joint `json:"joints"`; Constraints []Constraint `json:"constraints"` }
type Pose struct { SourceRevision string `json:"source_revision"`; Coordinates map[string][]float64 `json:"coordinates"` }
type JointFrame struct { ID string `json:"id"`; Parent string `json:"parent,omitempty"`; Kind string `json:"kind"`; Rest Frame `json:"rest"`; Posed Frame `json:"posed"`; Delta Frame `json:"delta"` }
type Residual struct { ID string `json:"id"`; Position float64 `json:"position_m"`; Angle float64 `json:"angle_rad"`; Passed bool `json:"passed"` }
type Result struct { Schema string `json:"schema"`; Revision string `json:"source_revision"`; Accepted bool `json:"accepted"`; Status string `json:"status"`; Frames []JointFrame `json:"frames"`; Residuals []Residual `json:"residuals"` }
var idPattern=regexp.MustCompile("^[A-Za-z][A-Za-z0-9_.-]{0,95}$")
func finite(x float64)bool{return !math.IsNaN(x)&&!math.IsInf(x,0)}
func vfinite(v Vec)bool{for _,x:=range v{if !finite(x){return false}};return true}
func dot(a,b Vec)float64{return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]}
func norm(a Vec)float64{return math.Sqrt(dot(a,a))}
func add(a,b Vec)Vec{return Vec{a[0]+b[0],a[1]+b[1],a[2]+b[2]}}
func sub(a,b Vec)Vec{return Vec{a[0]-b[0],a[1]-b[1],a[2]-b[2]}}
func mul(a Vec,k float64)Vec{return Vec{a[0]*k,a[1]*k,a[2]*k}}
func qnorm(q Quat)float64{return math.Sqrt(q[0]*q[0]+q[1]*q[1]+q[2]*q[2]+q[3]*q[3])}
func qvalid(q Quat)bool{for _,v:=range q{if !finite(v){return false}};return math.Abs(qnorm(q)-1)<=1e-10}
func qnormal(q Quat)Quat{n:=qnorm(q);for i:=range q{q[i]/=n};return q}
func qconj(q Quat)Quat{return Quat{q[0],-q[1],-q[2],-q[3]}}
func qmul(a,b Quat)Quat{return Quat{a[0]*b[0]-a[1]*b[1]-a[2]*b[2]-a[3]*b[3],a[0]*b[1]+a[1]*b[0]+a[2]*b[3]-a[3]*b[2],a[0]*b[2]-a[1]*b[3]+a[2]*b[0]+a[3]*b[1],a[0]*b[3]+a[1]*b[2]-a[2]*b[1]+a[3]*b[0]}}
func rotate(q Quat,v Vec)Vec{a:=qmul(qmul(q,Quat{0,v[0],v[1],v[2]}),qconj(q));return Vec{a[1],a[2],a[3]}}
func Identity()Frame{return Frame{Q:Quat{1,0,0,0}}}
func (f Frame) Valid()bool{return vfinite(f.T)&&qvalid(f.Q)}
func (f Frame) Point(v Vec)Vec{return add(f.T,rotate(f.Q,v))}
func (f Frame) Then(g Frame)Frame{return Frame{T:f.Point(g.T),Q:qnormal(qmul(f.Q,g.Q))}}
func (f Frame) Inverse()Frame{q:=qconj(f.Q);return Frame{T:rotate(q,mul(f.T,-1)),Q:q}}
func axisAngle(a Vec,t float64)Quat{h:=t/2;s:=math.Sin(h);return Quat{math.Cos(h),a[0]*s,a[1]*s,a[2]*s}}
func angle(a,b Quat)float64{q:=qmul(qconj(a),b);return 2*math.Atan2(math.Hypot(math.Hypot(q[1],q[2]),q[3]),math.Abs(q[0]))}
func arity(k string)int{switch k{case "fixed":return 0;case "revolute","prismatic":return 1;case "spherical":return 4;case "free":return 7};return -1}
func (r Rig) canonical()(Rig,[]string,error){
 if r.Schema!="oneirifact.rig/v0.2"||len(r.Joints)==0{return Rig{},nil,fmt.Errorf("schema or empty source")}
 s:=r;s.Joints=append([]Joint(nil),r.Joints...);s.Constraints=append([]Constraint{},r.Constraints...)
 sort.Slice(s.Joints,func(i,j int)bool{return s.Joints[i].ID<s.Joints[j].ID})
 sort.Slice(s.Constraints,func(i,j int)bool{return s.Constraints[i].ID<s.Constraints[j].ID})
 ids:=map[string]Joint{};children:=map[string][]string{};roots:=[]string{}
 for _,j:=range s.Joints{
  n:=arity(j.Kind)
  if !idPattern.MatchString(j.ID)||n<0||!j.Rest.Valid(){return Rig{},nil,fmt.Errorf("invalid joint %s",j.ID)}
  if _,ok:=ids[j.ID];ok{return Rig{},nil,fmt.Errorf("duplicate joint %s",j.ID)}
  if n==1{if !vfinite(j.Axis)||math.Abs(norm(j.Axis)-1)>1e-10||!finite(j.Min)||!finite(j.Max)||j.Min>0||j.Max<0{return Rig{},nil,fmt.Errorf("axis/limit %s",j.ID)}}else if j.Axis!=(Vec{})||j.Min!=0||j.Max!=0{return Rig{},nil,fmt.Errorf("unexpected scalar fields %s",j.ID)}
  ids[j.ID]=j
 }
 for _,j:=range s.Joints{if j.Parent==""{roots=append(roots,j.ID)}else{if _,ok:=ids[j.Parent];!ok{return Rig{},nil,fmt.Errorf("missing parent %s",j.ID)};children[j.Parent]=append(children[j.Parent],j.ID)}}
 order:=append([]string{},roots...)
 for i:=0;i<len(order);i++{order=append(order,children[order[i]]...)}
 if len(order)!=len(s.Joints){return Rig{},nil,fmt.Errorf("kinematic cycle; use explicit constraints")}
 seen:=map[string]bool{}
 for _,c:=range s.Constraints{
  if !idPattern.MatchString(c.ID)||seen[c.ID]||c.A==c.B||!c.LocalA.Valid()||!c.LocalB.Valid()||!finite(c.PositionTol)||c.PositionTol<=0||!finite(c.AngleTol){return Rig{},nil,fmt.Errorf("constraint %s",c.ID)}
  if _,ok:=ids[c.A];!ok{return Rig{},nil,fmt.Errorf("unknown constraint body")};if _,ok:=ids[c.B];!ok{return Rig{},nil,fmt.Errorf("unknown constraint body")}
  if c.Kind=="frame"{if c.AngleTol<=0||c.AngleTol>math.Pi{return Rig{},nil,fmt.Errorf("angle tolerance")}}else if c.Kind!="point"||c.AngleTol!=0{return Rig{},nil,fmt.Errorf("constraint kind")}
  seen[c.ID]=true
 }
 return s,order,nil
}
func (r Rig) Revision()(string,error){s,_,err:=r.canonical();if err!=nil{return "",err};b,err:=json.Marshal(s);if err!=nil{return "",err};h:=sha256.Sum256(b);return hex.EncodeToString(h[:]),nil}
func motion(j Joint,x []float64)(Frame,error){
 f:=Identity();if len(x)!=arity(j.Kind){return f,fmt.Errorf("coordinate arity %s",j.ID)}
 for _,v:=range x{if !finite(v){return f,fmt.Errorf("nonfinite coordinate")}}
 switch j.Kind{
 case "fixed":
 case "revolute","prismatic":
  if x[0]<j.Min||x[0]>j.Max{return f,fmt.Errorf("joint limit %s",j.ID)}
  if j.Kind=="revolute"{f.Q=axisAngle(j.Axis,x[0])}else{f.T=mul(j.Axis,x[0])}
 case "spherical":f.Q=Quat{x[0],x[1],x[2],x[3]}
 case "free":f.T=Vec{x[0],x[1],x[2]};f.Q=Quat{x[3],x[4],x[5],x[6]}
 }
 if !f.Valid(){return Identity(),fmt.Errorf("invalid pose frame %s",j.ID)};f.Q=qnormal(f.Q);return f,nil
}
// Evaluate verifies a supplied pose; it does not solve constraints. HELD_CONSTRAINT
// is diagnostic only and must never be treated as an admitted derived model.
func Evaluate(r Rig,p Pose)(Result,error){
 s,order,err:=r.canonical();if err!=nil{return Result{},err};rev,err:=s.Revision();if err!=nil{return Result{},err};if p.SourceRevision!=rev{return Result{},fmt.Errorf("stale source revision")}
 ids:=map[string]Joint{};for _,j:=range s.Joints{ids[j.ID]=j}
 for id:=range p.Coordinates{j,ok:=ids[id];if !ok||j.Kind=="fixed"{return Result{},fmt.Errorf("unknown or fixed coordinate %s",id)}}
 res:=Result{Schema:"oneirifact.rig-evaluation/v0.2",Revision:rev,Accepted:true,Status:"ACCEPTED_KINEMATIC",Frames:[]JointFrame{},Residuals:[]Residual{}}
 rest:=map[string]Frame{};posed:=map[string]Frame{}
 for _,id:=range order{
  j:=ids[id];x,ok:=p.Coordinates[id];if !ok&&arity(j.Kind)>0{return Result{},fmt.Errorf("missing coordinates %s",id)}
  m,err:=motion(j,x);if err!=nil{return Result{},err}
  a,b:=Identity(),Identity();if j.Parent!=""{a=rest[j.Parent];b=posed[j.Parent]}
  j.Rest.Q=qnormal(j.Rest.Q);a=a.Then(j.Rest);b=b.Then(j.Rest).Then(m)
  if !a.Valid()||!b.Valid(){return Result{},fmt.Errorf("nonfinite derived frame")}
  rest[id]=a;posed[id]=b;d:=b.Then(a.Inverse());if !d.Valid(){return Result{},fmt.Errorf("invalid delta")}
  res.Frames=append(res.Frames,JointFrame{ID:id,Parent:j.Parent,Kind:j.Kind,Rest:a,Posed:b,Delta:d})
 }
 for _,c:=range s.Constraints{
  a:=posed[c.A].Then(c.LocalA);b:=posed[c.B].Then(c.LocalB);dist:=norm(sub(a.T,b.T));rot:=angle(a.Q,b.Q)
  pass:=finite(dist)&&finite(rot)&&dist<=c.PositionTol&&(c.Kind=="point"||rot<=c.AngleTol)
  res.Residuals=append(res.Residuals,Residual{c.ID,dist,rot,pass});if !pass{res.Accepted=false;res.Status="HELD_CONSTRAINT"}
 }
 return res,nil
}
