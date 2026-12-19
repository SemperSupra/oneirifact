package core
import("testing";"math";"fmt")
func fixture()Rig{return Rig{Schema:"oneirifact.rig/v0.2",Joints:[]Joint{{ID:"root",Kind:"fixed",Rest:Identity()},{ID:"hinge",Parent:"root",Kind:"revolute",Rest:Frame{T:Vec{1,0,0},Q:Quat{1,0,0,0}},Axis:Vec{0,0,1},Min:-math.Pi,Max:math.Pi},{ID:"slide",Parent:"hinge",Kind:"prismatic",Rest:Frame{T:Vec{0,1,0},Q:Quat{1,0,0,0}},Axis:Vec{0,1,0},Min:-2,Max:2}}}}
func TestFramesAndRevision(t *testing.T){r:=fixture();v,e:=r.Revision();if e!=nil{t.Fatal(e)};p:=Pose{v,map[string][]float64{"hinge":{math.Pi/2},"slide":{1}}};a,e:=Evaluate(r,p);if e!=nil||!a.Accepted{t.Fatal(a,e)};f:=a.Frames[2];if norm(sub(f.Posed.T,Vec{-1,0,0}))>1e-10{t.Fatal(f)}
 r.Joints[0],r.Joints[2]=r.Joints[2],r.Joints[0];w,e:=r.Revision();if e!=nil||v!=w{t.Fatal("order affected revision")}
 p.SourceRevision="stale";if _,e=Evaluate(r,p);e==nil{t.Fatal("stale accepted")}
}
func TestInvalidAndConstraint(t *testing.T){
 r:=fixture();r.Constraints=[]Constraint{{ID:"loop",Kind:"point",A:"root",B:"slide",LocalA:Identity(),LocalB:Identity(),PositionTol:1e-8}}
 rev,_:=r.Revision();p:=Pose{rev,map[string][]float64{"hinge":{0},"slide":{0}}};a,e:=Evaluate(r,p);if e!=nil||a.Accepted||a.Status!="HELD_CONSTRAINT"{t.Fatal(a,e)}
 for _,x:=range [][]float64{{3},{math.NaN()},{0,1}}{p.Coordinates["slide"]=x;if _,e:=Evaluate(r,p);e==nil{t.Fatal("bad coordinate")}}
 p.Coordinates["slide"]=[]float64{0};p.Coordinates["root"]=[]float64{};if _,e:=Evaluate(r,p);e==nil{t.Fatal("fixed command")}
 r.Joints[0].Parent="slide";if _,e:=r.Revision();e==nil{t.Fatal("cycle")}
}
func TestLargeAndMultiAxis(t *testing.T){
 r:=Rig{Schema:"oneirifact.rig/v0.2"};last:=""
 for i:=0;i<600;i++{id:=fmt.Sprintf("b%04d",i);r.Joints=append(r.Joints,Joint{ID:id,Parent:last,Kind:"fixed",Rest:Frame{T:Vec{0,.001,0},Q:Quat{1,0,0,0}}});last=id}
 r.Joints=append(r.Joints,Joint{ID:"ball",Parent:last,Kind:"spherical",Rest:Identity()},Joint{ID:"free",Kind:"free",Rest:Identity()})
 rev,e:=r.Revision();if e!=nil{t.Fatal(e)};q:=math.Sqrt(.5);p:=Pose{rev,map[string][]float64{"ball":{q,q,0,0},"free":{1,2,3,1,0,0,0}}}
 a,e:=Evaluate(r,p);if e!=nil||!a.Accepted||len(a.Frames)!=602{t.Fatal(e)}
 for _,f:=range a.Frames{if f.ID=="ball"&&norm(sub(f.Posed.Point(Vec{0,1,0}),Vec{0,.6,1}))>1e-10{t.Fatal(f)};if f.ID=="free"&&f.Posed.T!=(Vec{1,2,3}){t.Fatal(f)}}
 p.Coordinates["ball"]=[]float64{2,0,0,0};if _,e:=Evaluate(r,p);e==nil{t.Fatal("nonunit quaternion")}
}
