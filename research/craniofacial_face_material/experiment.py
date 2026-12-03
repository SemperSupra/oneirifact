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

from artisynth.core.materials import MooneyRivlinMaterial
KEYS=["C10","C01","C11","C20","C02","BulkModulus"]
def parameters(mat):
    return [float(getattr(mat,"get"+k)()) for k in KEYS]
def fixed_parameters(fem):
    return [float(fem.getDensity()),float(fem.getParticleDamping()),float(fem.getStiffnessDamping())]
def run():
    assert CLASS.endswith("BadinJawTongueFaceDemo")
    w=PrintWriter(File(OUT,"elements.tsv")); meta=PrintWriter(File(OUT,"cases.tsv")); motion=PrintWriter(File(OUT,"motion.tsv")); matlog=PrintWriter(File(OUT,"material.tsv"))
    try:
        emit(w,["case","frame","time_s","path","element_class","elements","integration_points","nonpositive_points","min_detF","max_detF","volume_ratio","independent_checks","max_relative_native_det_error"])
        emit(meta,["case","condition","activation","last_time_s","status","min_detF","nonpositive_points","other_material_changes"])
        emit(motion,["case","frame","time_s","path","max_displacement_native","rms_displacement_native","max_vs_condition_rest_native","rms_vs_condition_rest_native","primary_excitation"])
        emit(matlog,["case","material_class","parameter","original","trial","expected_scale"])
        initial=None;original=None;rest_by_condition={}
        conditions=[("nominal",1.,1.),("softer",.75,.75),("stiffer",1.5,1.5),("bulk_only",1.,1.5)]
        for condition,dev,bulk in conditions:
            for activated in [False,True]:
                case=condition+("_active" if activated else "_rest")
                objects=load()
                root().setMaxStepSize(.002)
                assert abs(float(root().getMaxStepSize())-.002)<1e-10
                start=snapshot(objects)
                if initial is None:initial=start
                else:
                    assert set(start)==set(initial)
                    assert max(delta(initial[k],start[k]) for k in initial)<1e-7
                face=[c for path,c,kind,n,e,b in objects if kind=="fem" and name(c)=="badinface"]
                assert len(face)==1
                face=face[0];mat=face.getMaterial()
                assert isinstance(mat,MooneyRivlinMaterial),java_type(mat)
                # Refuse spatially-varying fields rather than altering a different
                # constitutive law from the one declared in this experiment.
                assert all(getattr(mat,"get"+k+"Field")() is None for k in KEYS)
                before=parameters(mat);assert all(finite(v) for v in before)
                assert before[0]>0 and before[-1]>0
                if original is None:original=before
                else:assert before==original
                fixed=fixed_parameters(face)
                musclemat=face.getMuscleMaterial();muscle_class=java_type(musclemat)
                muscle_stress=float(musclemat.getMaxStress())
                other=[(path,c,c.getMaterial(),str(c.getMaterial())) for path,c,kind,n,e,b in objects if kind=="fem" and c!=face]
                scales=[dev]*5+[bulk]
                if dev!=1. or bulk!=1.:
                    trial=mat.clone()
                    for k,v,g in zip(KEYS,before,scales):getattr(trial,"set"+k)(v*g)
                    face.setMaterial(trial)
                current=face.getMaterial();after=parameters(current)
                assert parameters(mat)==before
                assert fixed_parameters(face)==fixed
                assert java_type(face.getMuscleMaterial())==muscle_class and float(face.getMuscleMaterial().getMaxStress())==muscle_stress
                changes=sum(int(str(c.getMaterial())!=text or c.getMaterial()!=m) for path,c,m,text in other)
                assert changes==0
                for k,v,z,g in zip(KEYS,before,after,scales):
                    assert abs(z-v*g)<1e-8*max(1.,abs(v*g))
                    emit(matlog,[case,java_type(current),k,v,z,g])
                prepared=prepare(objects)
                hits=[b for o in objects for b in o[5] if name(b)=="ZYG"]
                assert len(hits)==1
                b=hits[0];assert abs(float(b.getExcitation()))<1e-8
                b.setExcitation(.1 if activated else 0.)
                minimum=1e100;badtotal=0;last=0.;status="POSITIVE_SAMPLED_COMPLETED"
                if not activated:rest_by_condition[condition]={}
                for frame in range(5):
                    if frame:
                        if frame==4:b.setExcitation(0.)
                        play(.01);waitForStop()
                    t=float(getTime())
                    if abs(t-frame*.01)>1e-7:
                        status="HELD_SOLVER_STOPPED";break
                    last=t
                    mn,bad=inspect(prepared,w,case,frame)
                    minimum=min(minimum,mn);badtotal+=bad
                    now=snapshot(objects)
                    if not activated:rest_by_condition[condition][frame]=now
                    for path,v in sorted(now.items()):
                        mm,rr=dist_stats(start[path],v)
                        ref=rest_by_condition[condition].get(frame)
                        am,ar=dist_stats(ref[path],v) if ref is not None else (-1.,-1.)
                        emit(motion,[case,frame,t,path,mm,rr,am,ar,float(b.getExcitation())])
                    if bad:
                        status="HELD_NONPOSITIVE_DETERMINANT";break
                assert parameters(face.getMaterial())==after and parameters(mat)==before
                emit(meta,[case,condition,int(activated),last,status,minimum,badtotal,changes])
                print("FACE_MATERIAL_CASE "+case+" "+status+" "+str(last)+" "+str(minimum))
    finally:
        w.close();meta.close();motion.close();matlog.close()
try:
    run()
    quit()
except BaseException as e:
    print("FACE_MATERIAL_ERROR "+str(type(e))+" "+str(e))
    raise
