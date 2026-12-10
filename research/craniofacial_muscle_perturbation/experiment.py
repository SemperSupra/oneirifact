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

from artisynth.core.materials import AxialMuscleMaterial
def all_bundles(objects):
    result={}
    for path,c,kind,nodes,elems,bundles in objects:
        for b in bundles:
            k=path+"/"+name(b)
            assert k not in result
            result[k]=b
    return result
def capacities(bundles):
    result={}
    for k,b in bundles.items():
        for i,f in enumerate(b.getFibres()):
            mat=f.getMaterial()
            if isinstance(mat,AxialMuscleMaterial):
                result[(k,i)]=float(mat.getMaxForce())
    return result
def force_summary(b):
    forces=[];lengths=[]
    for f in b.getFibres():
        forces.append(Math.sqrt(sum(x*x for x in xyz(f.getForce()))))
        lengths.append(float(f.getLength()))
    assert forces and all(finite(x) for x in forces+lengths)
    return sum(forces),max(forces),sum(lengths)/len(lengths)
def run():
    assert CLASS.endswith("BadinJawTongueFaceDemo")
    w=PrintWriter(File(OUT,"elements.tsv")); m=PrintWriter(File(OUT,"cases.tsv")); motion=PrintWriter(File(OUT,"motion.tsv")); muscle=PrintWriter(File(OUT,"muscle.tsv"))
    try:
        emit(w,["case","frame","time_s","path","element_class","elements","integration_points","nonpositive_points","min_detF","max_detF","volume_ratio","independent_checks","max_relative_native_det_error"])
        emit(m,["case","nerve_gain","junction_gain","capacity_gain","last_time_s","status","min_detF","nonpositive_points","changed_fibre_materials","other_capacity_changes"])
        emit(motion,["case","frame","time_s","path","max_motion_native","rms_motion_native","max_vs_authored_native","rms_vs_authored_native","max_vs_full_native","max_vs_nerve_native"])
        emit(muscle,["case","frame","time_s","bundle","intent","nerve_output","junction_output","primary_excitation","net_excitation","capacity_sum_native","sum_fibre_force_norm_native","max_fibre_force_norm_native","mean_fibre_length_native"])
        saved={};initial=None;baseline_cap=None
        cases=[("authored",0.,1.,1.,1.),("full",.1,1.,1.,1.),("nerve_half",.1,.5,1.,1.),("junction_half",.1,1.,.5,1.),("capacity_half",.1,1.,1.,.5)]
        for case,intent0,ng,jg,cg in cases:
            objects=load()
            root().setMaxStepSize(.002)
            assert abs(float(root().getMaxStepSize())-.002)<1e-10
            start=snapshot(objects)
            if initial is None:initial=start
            else:
                assert set(start)==set(initial)
                assert max(delta(initial[k],start[k]) for k in initial)<1e-7
            prepared=prepare(objects)
            bundles=all_bundles(objects);assert len(bundles)==32
            hits=[(k,b) for k,b in bundles.items() if name(b)=="ZYG"]
            assert len(hits)==1
            key,b=hits[0];fibres=list(b.getFibres());assert len(fibres)==14 and b.getFibresActive()
            before=float(b.getExcitation());assert abs(before)<1e-8
            cap0=capacities(bundles)
            if baseline_cap is None:baseline_cap=cap0
            else:assert cap0==baseline_cap
            changed=0
            if cg!=1.:
                for f in fibres:
                    mat=f.getMaterial();assert isinstance(mat,AxialMuscleMaterial)
                    old=float(mat.getMaxForce());assert old>0
                    trial=mat.clone();trial.setMaxForce(old*cg);f.setMaterial(trial)
                    assert abs(float(f.getMaterial().getMaxForce())-old*cg)<1e-8*max(1.,old)
                    changed+=1
            cap1=capacities(bundles)
            assert set(cap0)==set(cap1)
            other=sum(int(cap0[k]!=cap1[k]) for k in cap0 if k[0]!=key)
            assert other==0
            assert all(abs(cap1[k]-cap0[k]*cg)<1e-8*max(1.,cap0[k]) for k in cap0 if k[0]==key)
            assert len([k for k in cap0 if k[0]==key])==14
            capsum=sum(cap1[k] for k in cap1 if k[0]==key)
            b.setExcitation(intent0*ng*jg)
            minimum=1e100;badtotal=0;last=0.;status="POSITIVE_SAMPLED_COMPLETED"
            saved[case]={}
            for frame in range(5):
                intent=intent0 if frame<4 else 0.
                if frame:
                    if frame==4:b.setExcitation(0.)
                    play(.01);waitForStop()
                t=float(getTime())
                if abs(t-frame*.01)>1e-7:
                    status="HELD_SOLVER_STOPPED";break
                last=t
                mn,bad=inspect(prepared,w,case,frame)
                minimum=min(minimum,mn);badtotal+=bad
                now=snapshot(objects);saved[case][frame]=now
                for path,v in sorted(now.items()):
                    mm,rr=dist_stats(start[path],v)
                    am,ar=dist_stats(saved["authored"][frame][path],v) if frame in saved["authored"] else (-1.,-1.)
                    fm=delta(saved["full"][frame][path],v) if "full" in saved and frame in saved["full"] else -1.
                    nm=delta(saved["nerve_half"][frame][path],v) if "nerve_half" in saved and frame in saved["nerve_half"] else -1.
                    emit(motion,[case,frame,t,path,mm,rr,am,ar,fm,nm])
                force,maxforce,length=force_summary(b)
                actual=float(b.getExcitation());net=float(b.getNetExcitation())
                assert abs(actual-intent*ng*jg)<1e-7
                emit(muscle,[case,frame,t,"ZYG",intent,intent*ng,intent*ng*jg,actual,net,capsum,force,maxforce,length])
                if bad:
                    status="HELD_NONPOSITIVE_DETERMINANT";break
            emit(m,[case,ng,jg,cg,last,status,minimum,badtotal,changed,other])
            print("MUSCLE_PERTURBATION_CASE "+case+" "+status+" "+str(last)+" "+str(minimum))
    finally:
        w.close();m.close();motion.close();muscle.close()
try:
    run()
    quit()
except BaseException as e:
    print("MUSCLE_PERTURBATION_ERROR "+str(type(e))+" "+str(e))
    raise
