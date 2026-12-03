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
def run():
    assert CLASS.endswith("BadinJawTongueFaceDemo")
    w=PrintWriter(File(OUT,"elements.tsv")); meta=PrintWriter(File(OUT,"cases.tsv")); layer=PrintWriter(File(OUT,"layers.tsv")); response=PrintWriter(File(OUT,"layer-motion.tsv")); memberships=PrintWriter(File(OUT,"bundle-layer.tsv"))
    try:
        emit(w,["case","frame","time_s","path","element_class","elements","integration_points","nonpositive_points","min_detF","max_detF","volume_ratio","independent_checks","max_relative_native_det_error"])
        emit(meta,["case","region","active","last_time_s","status","min_detF","nonpositive_points","inner_nodes","outer_nodes","shared_nodes","changed_elements"])
        emit(layer,["case","region","elements","unique_nodes","rest_volume_native3","changed_elements","c10_min","c10_max","c20_min","c20_max"])
        emit(response,["case","frame","time_s","region","nodes","rms_displacement_native","rms_vs_paired_rest_native","max_vs_paired_rest_native"])
        emit(memberships,["bundle","region","element_descriptors"])
        initial=None;rest_by_region={};prior_partition=None
        for region in ("nominal","superficial","deep"):
            for activated in (False,True):
                case=region+("_active" if activated else "_rest")
                objects=load();root().setMaxStepSize(.002)
                start=snapshot(objects)
                if initial is None:initial=start
                else:assert set(initial)==set(start) and max(delta(initial[k],start[k]) for k in initial)<1e-7
                face=[c for p,c,k,n,e,b in objects if k=="fem" and name(c)=="badinface"][0]
                groups,ni,no,ns=layer_partition(face)
                signature={k:sorted(int(e.getNumber()) for e in v) for k,v in groups.items()}
                if prior_partition is None:
                    prior_partition=signature
                    for b in face.getMuscleBundles():
                        ids=[int(d.getElement().getNumber()) for d in b.getElements()]
                        for k,es in sorted(signature.items()):emit(memberships,[name(b),k,sum(int(i in set(es)) for i in ids)])
                else:assert signature==prior_partition
                mat=face.getMaterial();assert isinstance(mat,MooneyRivlinMaterial)
                assert mat.getC10Field() is None and mat.getC20Field() is None
                c10=float(mat.getC10());c20=float(mat.getC20());bulk=float(mat.getBulkModulus())
                assert c10>0 and c20>0
                fields=[]
                if region!="nominal":
                    for key,v in [("C10",c10),("C20",c20)]:
                        f=ScalarElementField("rdte_"+key,face,v)
                        for e in groups[region]:f.setValue(e,v*.5)
                        face.addField(f);fields.append(f)
                    clone=mat.clone();clone.setC10Field(fields[0]);clone.setC20Field(fields[1]);face.setMaterial(clone)
                current=face.getMaterial()
                assert float(current.getBulkModulus())==bulk and mat.getC10Field() is None and mat.getC20Field() is None
                if fields:assert current.getC10Field() is not None and current.getC20Field() is not None
                face_nodes={int(n.getNumber()):n for n in face.getNodes()}
                node_sets={};changed=0
                for k,es in sorted(groups.items()):
                    ids=sorted(set(int(n.getNumber()) for e in es for n in e.getNodes()))
                    node_sets[k]=ids
                    expected=.5 if k==region else 1.
                    vals10=[];vals20=[];vol=0.
                    M=Matrix3d()
                    for e in es:
                        vals10.append(float(fields[0].getValue(e)) if fields else c10)
                        vals20.append(float(fields[1].getValue(e)) if fields else c20)
                        assert abs(vals10[-1]-c10*expected)<1e-10 and abs(vals20[-1]-c20*expected)<1e-10
                        for ip in list(e.getIntegrationPoints())[:e.numIntegrationPoints()]:
                            ip.computeRestJacobian(M,e.getNodes());d=float(M.determinant())
                            assert d>0;vol+=d*float(ip.getWeight())
                    assert vol>0
                    ch=len(es) if expected==.5 else 0;changed+=ch
                    emit(layer,[case,k,len(es),len(ids),vol,ch,min(vals10),max(vals10),min(vals20),max(vals20)])
                prepared=prepare(objects)
                hits=[b for o in objects for b in o[5] if name(b)=="OOM"];assert len(hits)==1
                b=hits[0];assert abs(float(b.getExcitation()))<1e-8
                b.setExcitation(.1 if activated else 0.)
                minimum=1e100;badtotal=0;last=0.;status="POSITIVE_SAMPLED_COMPLETED"
                startnodes={k:[xyz(face_nodes[i].getPosition()) for i in ids] for k,ids in node_sets.items()}
                if not activated:rest_by_region[region]={}
                for frame in range(5):
                    if frame:
                        if frame==4:b.setExcitation(0.)
                        play(.01);waitForStop()
                    t=float(getTime())
                    if abs(t-frame*.01)>1e-7:status="HELD_SOLVER_STOPPED";break
                    last=t;mn,bad=inspect(prepared,w,case,frame);minimum=min(minimum,mn);badtotal+=bad
                    now={k:[xyz(face_nodes[i].getPosition()) for i in ids] for k,ids in node_sets.items()}
                    if not activated:rest_by_region[region][frame]=now
                    for k,v in sorted(now.items()):
                        mm,rr=dist_stats(startnodes[k],v)
                        ref=rest_by_region[region].get(frame)
                        am,ar=dist_stats(ref[k],v) if ref is not None else (-1.,-1.)
                        emit(response,[case,frame,t,k,len(v),rr,ar,am])
                    if bad:status="HELD_NONPOSITIVE_DETERMINANT";break
                emit(meta,[case,region,int(activated),last,status,minimum,badtotal,ni,no,ns,changed])
                print("LAYER_MATERIAL_CASE "+case+" "+status+" "+str(last)+" "+str(minimum))
    finally:
        w.close();meta.close();layer.close();response.close();memberships.close()
try:
    run();quit()
except BaseException as e:
    print("LAYER_MATERIAL_ERROR "+str(type(e))+" "+str(e));raise
