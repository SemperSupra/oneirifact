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

# Pair identity is independent of native handler endpoint order. Never attribute
# an aggregate face-self response to the two lip meshes.
def is_lip_pair(a,b,upper,lower):
    return (a==upper and b==lower) or (a==lower and b==upper)

def area_status(area,handlers):
    assert finite(area) and (area>=0 or area==-1),area
    if not handlers:
        assert area==0
        return "NO_HANDLER"
    return "UNAVAILABLE" if area==-1 else "MEASURED"

def run():
    assert CLASS.endswith("BadinJawTongueFaceDemo")
    w=PrintWriter(File(OUT,"elements.tsv")); meta=PrintWriter(File(OUT,"cases.tsv")); contact=PrintWriter(File(OUT,"contact.tsv"))
    try:
        emit(w,["case","frame","time_s","path","element_class","elements","integration_points","nonpositive_points","min_detF","max_detF","volume_ratio","independent_checks","max_relative_native_det_error"])
        emit(meta,["case","enabled","last_time_s","status","min_detF","nonpositive_points","upper_vertices","lower_vertices","upper_faces","lower_faces"])
        emit(contact,["case","frame","time_s","enabled","in_contact","contact_records","handler_count","area0_native2","area1_native2","force_map0","force_map1","sum_force_norm0_native","sum_force_norm1_native","pair_identity_verified","area0_status","area1_status"])
        initial=None
        for case,enabled in [("authored_enabled",True),("oom_enabled",True),("oom_disabled",False)]:
            objects=load();root().setMaxStepSize(.002);start=snapshot(objects)
            if initial is None:initial=start
            else:assert set(initial)==set(start) and max(delta(initial[k],start[k]) for k in initial)<1e-7
            face=[c for p,c,k,n,e,b in objects if k=="fem" and name(c)=="badinface"][0]
            mech=find("models/jawmodel");assert mech is not None
            upper=face.getMeshComp("upperlip");lower=face.getMeshComp("lowerlip")
            assert upper is not None and lower is not None
            uv=upper.getMesh().numVertices();lv=lower.getMesh().numVertices()
            uf=upper.getMesh().numFaces();lf=lower.getMesh().numFaces()
            assert min(uv,lv,uf,lf)>0
            behavior=mech.getCollisionBehavior(face,face);assert behavior is not None and behavior.isEnabled()
            behavior.setEnabled(enabled);assert behavior.isEnabled()==enabled
            # Keep source mechanical face-self behavior; query the specific
            # named pair through CollisionManager's transient response API.
            manager=mech.getCollisionManager()
            assert upper!=lower
            assert is_lip_pair(upper,lower,upper,lower)
            assert is_lip_pair(lower,upper,upper,lower)
            assert not is_lip_pair(upper,upper,upper,lower)
            assert not is_lip_pair(face,lower,upper,lower)
            prepared=prepare(objects)
            hits=[b for o in objects for b in o[5] if name(b)=="OOM"];assert len(hits)==1
            hits[0].setExcitation(.0 if case=="authored_enabled" else .1)
            minimum=1e100;badtotal=0;last=0.;status="POSITIVE_SAMPLED_COMPLETED"
            for frame in range(5):
                if frame:
                    if frame==4:hits[0].setExcitation(0.)
                    play(.01);waitForStop()
                t=float(getTime())
                if abs(t-frame*.01)>1e-7:status="HELD_SOLVER_STOPPED";break
                last=t;mn,bad=inspect(prepared,w,case,frame);minimum=min(minimum,mn);badtotal+=bad
                response=manager.getCollisionResponse(upper,lower)
                assert response is not None
                handlers=list(response.getHandlers())
                assert len(handlers)<=1
                for h in handlers:
                    assert is_lip_pair(h.getCollidable(0),h.getCollidable(1),upper,lower), "unexpected handler pair"
                    assert h.getBodyIndex(upper) in (0,1)
                    assert h.getBodyIndex(lower)==1-h.getBodyIndex(upper)
                vals=[]
                for idx in (0,1):
                    fmap=response.getContactForces(idx)
                    area=float(response.getContactArea(idx))
                    norm=sum(Math.sqrt(sum(x*x for x in xyz(v))) for v in fmap.values())
                    assert finite(area) and finite(norm)
                    vals.append((area,len(fmap),norm,area_status(area,handlers)))
                records=list(response.getContactData())
                if not handlers:
                    assert not response.inContact() and not records
                    assert vals[0][1]==vals[1][1]==0
                emit(contact,[case,frame,t,int(enabled),int(response.inContact()),len(records),len(handlers),vals[0][0],vals[1][0],vals[0][1],vals[1][1],vals[0][2],vals[1][2],1,vals[0][3],vals[1][3]])
                if bad:status="HELD_NONPOSITIVE_DETERMINANT";break
            emit(meta,[case,int(enabled),last,status,minimum,badtotal,uv,lv,uf,lf])
            print("LIP_CONTACT_CASE "+case+" "+status+" "+str(last)+" "+str(minimum))
    finally:
        w.close();meta.close();contact.close()
try:
    run();quit()
except BaseException as ex:
    # Exit the headless runtime rather than wait for the interactive timeout.
    print("LIP_CONTACT_ERROR "+str(type(ex))+" "+str(ex))
    import traceback
    traceback.print_exc()
    System.exit(1)
