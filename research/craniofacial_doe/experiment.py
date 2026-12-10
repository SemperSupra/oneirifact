# Bounded research-use execution of an unmodified publisher model.
# Raw donor coordinates never leave the process. Emit aggregate diagnostics only.
from java.lang import System, Double, Math
from java.io import PrintWriter, File
from artisynth.core.modelbase import CompositeComponent
from artisynth.core.femmodels import FemModel3d
from artisynth.core.mechmodels import RigidBody
OUT=System.getenv("ONEIRIFACT_ANATOMY_OUT")
CLASS=System.getenv("ONEIRIFACT_ANATOMY_CLASS")
def safe(x):
    return str(x).replace("\t"," ").replace("\n"," ").replace("\r"," ")
def emit(w,row):
    w.println("\t".join([safe(x) for x in row]))
    w.flush()
def java_type(c):
    # Jython represents Java Class instances as PyJavaType; getName() on
    # that wrapper may resolve the model class method rather than Class.getName.
    t=type(c)
    s=str(t)
    if s.startswith("<type \'") and s.endswith("\'>"):
        return s[7:-2]
    module=str(t.__module__)
    n=str(t.__name__)
    return n if "." in n else module+"."+n

def name(c):
    return c.getName() or str(c.getNumber())
def xyz(p):
    q=[float(p.x),float(p.y),float(p.z)]
    assert all(not Double.isNaN(v) and not Double.isInfinite(v) for v in q)
    return q
def collect(c,path,depth,out,visited):
    assert depth<32
    visited[0]+=1
    assert visited[0]<100000
    if isinstance(c,FemModel3d):
        bundles=list(c.getMuscleBundles()) if hasattr(c,"getMuscleBundles") else []
        nodes=list(c.getNodes())
        elems=list(c.getElements())
        if not nodes or not elems:
            print("ANATOMY_EMPTY_FEM "+path)
            return
        assert len(nodes)<200000,("node budget",path,len(nodes))
        out.append((path,c,"fem",nodes,elems,bundles))
        return
    if isinstance(c,RigidBody):
        out.append((path,c,"rigid",[],[],[]))
        return
    if isinstance(c,CompositeComponent):
        for i in range(c.numComponents()):
            q=c.get(i)
            collect(q,path+"/"+str(i)+":"+name(q),depth+1,out,visited)
def load():
    print("ANATOMY_STAGE load "+CLASS)
    loadModel(CLASS)
    r=root()
    actual=java_type(r)
    print("ANATOMY_STAGE root "+actual)
    assert actual==CLASS,("root identity",actual,CLASS)
    assert abs(float(getTime()))<1e-8
    objects=[]
    print("ANATOMY_STAGE collect")
    collect(r,"root",0,objects,[0])
    print("ANATOMY_STAGE objects "+str(len(objects)))
    assert len(objects)>1
    assert any(o[2]=="fem" for o in objects) and any(o[2]=="rigid" for o in objects)
    assert sum(len(o[3]) for o in objects)<300000
    return objects
def snapshot(objects):
    result={}
    for path,c,kind,nodes,elems,bundles in objects:
        result[path]=[xyz(n.getPosition()) for n in nodes] if kind=="fem" else [xyz(c.getPose().p)]
    return result
def delta(a,b):
    assert len(a)==len(b)
    return max([Math.sqrt(sum((x-y)**2 for x,y in zip(p,q))) for p,q in zip(a,b)] or [0.0])

from maspack.matrix import Matrix3d
def finite(x):
    return not Double.isNaN(x) and not Double.isInfinite(x)
def determinant(a):
    return a[0][0]*(a[1][1]*a[2][2]-a[1][2]*a[2][1])-a[0][1]*(a[1][0]*a[2][2]-a[1][2]*a[2][0])+a[0][2]*(a[1][0]*a[2][1]-a[1][1]*a[2][0])
def jacobian(coords,grads):
    return [[sum(p[i]*g[j] for p,g in zip(coords,grads)) for j in range(3)] for i in range(3)]

# Native quadrature oracle with an independent sampled determinant check.
# All donor coordinates and per-node trajectory comparisons stay in memory.
def prepare(objects):
    result=[]
    for path,c,kind,nodes,elems,bundles in objects:
        if kind!="fem":continue
        groups={}
        for i,e in enumerate(elems):
            key=java_type(e)
            assert str(e.getElementClass())=="VOLUMETRIC",key
            en=e.getNodes()
            ips=list(e.getIntegrationPoints())[:e.numIntegrationPoints()]
            assert ips
            points=[]
            for ip in ips:
                mr=Matrix3d();ip.computeRestJacobian(mr,en)
                jr=float(mr.determinant());wt=float(ip.getWeight())
                assert finite(jr) and jr>0 and finite(wt)
                points.append((ip,jr,wt))
            groups.setdefault(key,[]).append((en,points,i%127==0))
        result.append((path,groups))
    assert sum(len(es) for path,g in result for es in g.values())==7082
    return result
def inspect(prepared,w,case,frame):
    minimum=1e100;bad=0;total=0
    M=Matrix3d()
    for path,groups in prepared:
        for key,es in sorted(groups.items()):
            mn=1e100;mx=-1e100;b=0;n=0;rv=0.;cv=0.;err=0.;checks=0
            for en,points,verify in es:
                x=[xyz(z.getLocalPosition()) for z in en] if verify else None
                for ip,jr,wt in points:
                    ip.computeJacobian(M,en);jc=float(M.determinant())
                    assert finite(jc)
                    ratio=jc/jr
                    mn=min(mn,ratio);mx=max(mx,ratio);b+=int(jc<=0);n+=1
                    rv+=wt*jr;cv+=wt*jc
                    if verify:
                        calc=determinant(jacobian(x,[xyz(g) for g in ip.getGNs()]))
                        err=max(err,abs(calc-jc)/max(abs(calc),abs(jc),1e-12));checks+=1
            assert rv>0 and checks>0 and err<1e-6
            emit(w,[case,frame,float(getTime()),path,key,len(es),n,b,mn,mx,cv/rv,checks,err])
            minimum=min(minimum,mn);bad+=b;total+=n
    assert total==56020,total
    return minimum,bad
def dist_stats(a,b):
    assert len(a)==len(b) and len(a)>0
    q=[sum((x-y)**2 for x,y in zip(p,z)) for p,z in zip(a,b)]
    return Math.sqrt(max(q)),Math.sqrt(sum(q)/len(q))

from artisynth.models.face import BadinFaceDemo
from artisynth.core.fields import ScalarElementField
from artisynth.core.materials import MooneyRivlinMaterial
def layer_partition(face):
    inner=set(int(n.getNumber()) for n in BadinFaceDemo.getInnerNodes(face))
    outer=set(int(n.getNumber()) for n in BadinFaceDemo.getOuterNodes(face))
    allnodes=set(int(n.getNumber()) for n in face.getNodes())
    assert inner and outer and inner<=allnodes and outer<=allnodes
    groups={}
    for e in face.getElements():
        ids=set(int(n.getNumber()) for n in e.getNodes())
        i=bool(ids&inner);o=bool(ids&outer)
        key="overlap" if i and o else "deep" if i else "superficial" if o else "middle"
        groups.setdefault(key,[]).append(e)
    assert sum(len(v) for v in groups.values())==6342
    assert all(groups.get(k) for k in ("deep","middle","superficial"))
    return groups,len(inner),len(outer),len(inner&outer)
# Two preregistered, independently executable full factorial designs.
# No coordinates, raw donor meshes, or per-node trajectories leave process memory.
from java.nio.file import Files
from java.security import MessageDigest
from java.lang import String
DESIGN=System.getenv("ONEIRIFACT_DESIGN")
def load_schedule():
    path=System.getenv("ONEIRIFACT_SCHEDULE")
    expected=System.getenv("ONEIRIFACT_SCHEDULE_SHA256")
    assert path and expected and len(expected)==64
    raw=Files.readAllBytes(File(path).toPath())
    actual="".join("%02x"%(int(x)&255) for x in MessageDigest.getInstance("SHA-256").digest(raw))
    assert actual==expected,("schedule SHA256",actual,expected)
    lines=str(String(raw,"UTF-8")).splitlines()
    keys=["case","order","role","deep_scale","superficial_scale","ZYG","OOM","GGP_L"]
    assert lines[0].split("\t")==keys and len(lines)==13
    trials=[]
    for i,line in enumerate(lines[1:]):
        vals=line.split("\t");assert len(vals)==len(keys)
        r=dict(zip(keys,vals));assert int(r["order"])==i
        r["order"]=i
        assert r["role"] in ("corner","repeat","center")
        for k in keys[3:]:
            r[k]=float(r[k]);assert finite(r[k])
            assert (.5<=r[k]<=1.) if k.endswith("_scale") else (0.<=r[k]<=.1)
        trials.append(r)
    assert len(set(r["case"] for r in trials))==12
    print("DOE_SCHEDULE_SHA256 "+actual+" "+DESIGN)
    return trials
def run():
    assert CLASS.endswith("BadinJawTongueFaceDemo")
    assert DESIGN in ("material","activation")
    trials=load_schedule()
    w=PrintWriter(File(OUT,"elements.tsv")); meta=PrintWriter(File(OUT,"cases.tsv")); layer=PrintWriter(File(OUT,"layers.tsv")); response=PrintWriter(File(OUT,"motion.tsv")); ctrl=PrintWriter(File(OUT,"controls.tsv"))
    try:
        emit(w,["case","frame","time_s","path","element_class","elements","integration_points","nonpositive_points","min_detF","max_detF","volume_ratio","independent_checks","max_relative_native_det_error"])
        emit(meta,["case","order","role","last_time_s","status","min_detF","nonpositive_points","deep_scale","superficial_scale","ZYG","OOM","GGP_L","max_step_s","integrator","inner_nodes","outer_nodes","shared_nodes"])
        emit(layer,["case","region","elements","unique_nodes","expected_scale","c10_base","c20_base","c10_min","c10_max","c20_min","c20_max","bulk_base","bulk_actual"])
        emit(response,["case","frame","time_s","region","nodes","rms_displacement_native","max_displacement_native"])
        emit(ctrl,["case","frame","time_s","bundle","command","primary_excitation","net_excitation"])
        initial=None;prior_partition=None;integrator=None
        for trial in trials:
            case=trial["case"]
            deep=trial["deep_scale"];superficial=trial["superficial_scale"]
            cmds={k:trial[k] for k in ("ZYG","OOM","GGP_L")}
            objects=load();root().setMaxStepSize(.0005)
            assert abs(float(root().getMaxStepSize())-.0005)<1e-10
            mech=find("models/jawmodel");assert mech is not None
            actual_integrator=str(mech.getIntegrator())
            if integrator is None:integrator=actual_integrator
            else:assert actual_integrator==integrator
            start=snapshot(objects)
            if initial is None:initial=start
            else:assert set(initial)==set(start) and max(delta(initial[k],start[k]) for k in initial)<1e-7
            face=[c for p,c,k,n,e,b in objects if k=="fem" and name(c)=="badinface"][0]
            tongue=[c for p,c,k,n,e,b in objects if k=="fem" and name(c)=="tongue"][0]
            groups,ni,no,ns=layer_partition(face)
            assert (ni,no,ns)==(2180,2180,0) and set(groups)==set(["deep","middle","superficial"])
            signature={k:sorted(int(e.getNumber()) for e in v) for k,v in groups.items()}
            if prior_partition is None:prior_partition=signature
            else:assert signature==prior_partition
            mat=face.getMaterial();assert isinstance(mat,MooneyRivlinMaterial)
            assert mat.getC10Field() is None and mat.getC20Field() is None
            c10=float(mat.getC10());c20=float(mat.getC20());bulk=float(mat.getBulkModulus())
            assert c10>0 and c20>0
            scale={"deep":deep,"middle":1.,"superficial":superficial}
            fields=[]
            if deep!=1. or superficial!=1.:
                for key,v in [("C10",c10),("C20",c20)]:
                    f=ScalarElementField("rdte_"+key,face,v)
                    for region,es in groups.items():
                        if scale[region]!=1.:
                            for e in es:f.setValue(e,v*scale[region])
                    face.addField(f);fields.append(f)
                clone=mat.clone();clone.setC10Field(fields[0]);clone.setC20Field(fields[1]);face.setMaterial(clone)
            current=face.getMaterial()
            assert float(current.getBulkModulus())==bulk and mat.getC10Field() is None and mat.getC20Field() is None
            if fields:assert current.getC10Field() is not None and current.getC20Field() is not None
            face_nodes={int(n.getNumber()):n for n in face.getNodes()}
            node_sets={}
            for k,es in sorted(groups.items()):
                assert len(es)==2114
                ids=sorted(set(int(n.getNumber()) for e in es for n in e.getNodes()))
                node_sets[k]=[face_nodes[i] for i in ids]
                vals10=[];vals20=[]
                for e in es:
                    vals10.append(float(fields[0].getValue(e)) if fields else c10)
                    vals20.append(float(fields[1].getValue(e)) if fields else c20)
                    assert abs(vals10[-1]-c10*scale[k])<1e-10 and abs(vals20[-1]-c20*scale[k])<1e-10
                emit(layer,[case,k,len(es),len(ids),scale[k],c10,c20,min(vals10),max(vals10),min(vals20),max(vals20),bulk,float(current.getBulkModulus())])
            node_sets["face"]=list(face.getNodes());node_sets["tongue"]=list(tongue.getNodes())
            assert all(node_sets.values())
            targets={}
            for k in sorted(cmds):
                hits=[b for o in objects for b in o[5] if name(b)==k]
                assert len(hits)==1,(k,len(hits))
                targets[k]=hits[0];assert abs(float(hits[0].getExcitation()))<1e-8
                hits[0].setExcitation(cmds[k])
            prepared=prepare(objects)
            startnodes={k:[xyz(n.getPosition()) for n in ns_] for k,ns_ in node_sets.items()}
            minimum=1e100;badtotal=0;last=0.;status="POSITIVE_SAMPLED_COMPLETED"
            for frame in range(5):
                if frame:
                    if frame==4:
                        for b in targets.values():b.setExcitation(0.)
                    play(.01);waitForStop()
                t=float(getTime())
                if abs(t-frame*.01)>1e-7:status="HELD_SOLVER_STOPPED";break
                last=t;mn,bad=inspect(prepared,w,case,frame);minimum=min(minimum,mn);badtotal+=bad
                for k,ns_ in sorted(node_sets.items()):
                    mm,rr=dist_stats(startnodes[k],[xyz(n.getPosition()) for n in ns_])
                    emit(response,[case,frame,t,k,len(ns_),rr,mm])
                for k,b in sorted(targets.items()):
                    command=cmds[k] if frame<=3 else 0.
                    primary=float(b.getExcitation());net=float(b.getNetExcitation())
                    assert abs(primary-command)<1e-7 and finite(net)
                    emit(ctrl,[case,frame,t,k,command,primary,net])
                if bad:status="HELD_NONPOSITIVE_DETERMINANT";break
            emit(meta,[case,trial["order"],trial["role"],last,status,minimum,badtotal,deep,superficial,cmds["ZYG"],cmds["OOM"],cmds["GGP_L"],.0005,actual_integrator,ni,no,ns])
            print("DOE_CASE "+DESIGN+" "+case+" "+status+" "+str(last)+" "+str(minimum))
    finally:
        w.close();meta.close();layer.close();response.close();ctrl.close()
try:
    run();quit()
except BaseException as e:
    print("DOE_RUNTIME_ERROR "+str(type(e))+" "+str(e))
    System.exit(1)
