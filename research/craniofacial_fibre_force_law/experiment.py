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
from artisynth.core.mechmodels import MechSystemSolver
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
# Actual effective material law audit. Only detached clones of source materials
# are evaluated. Source properties, geometry and mechanics remain unchanged.
from artisynth.core.materials import ConstantAxialMuscle, LinearAxialMaterial
def finite(x):
    return not Double.isNaN(x) and not Double.isInfinite(x)
def law(mat,l,rate,rest,exc):
    return [float(mat.computeF(l,rate,rest,exc)),float(mat.computeDFdl(l,rate,rest,exc)),float(mat.computeDFdldot(l,rate,rest,exc))]
def signature(mat):
    return [(k,float(getattr(mat,k)())) for k in ("getOptLength","getMaxLength","getMaxForce","getDamping","getForceScaling","getPassiveFraction","getTendonRatio","getStiffness") if hasattr(mat,k)]
def probe(mat,L,rest):
    # Compare each alternate rest argument at the same length, rate and
    # activation. A finite grid is not proof of global independence.
    force=0.;dl=0.;dv=0.;n=0;bad=0;oracle=0.
    constant=java_type(mat)=="artisynth.core.materials.ConstantAxialMuscle"
    linear=java_type(mat)=="artisynth.core.materials.LinearAxialMaterial"
    for lr in (.8,1.,1.2):
        for rate in (-.1*L,0.,.1*L):
            for excitation in (0.,.1,.5):
                length=L*lr
                ref=law(mat,length,rate,rest,excitation)
                for alt in (.5*L,L,1.5*L):
                    v=law(mat,length,rate,alt,excitation);n+=1
                    if not all(finite(x) for x in ref+v):
                        bad+=1;continue
                    force=max(force,abs(ref[0]-v[0]));dl=max(dl,abs(ref[1]-v[1]));dv=max(dv,abs(ref[2]-v[2]))
                    if constant:
                        scale=float(mat.getForceScaling());mx=float(mat.getMaxForce());passive=float(mat.getPassiveFraction());damp=float(mat.getDamping())
                        oracle=max(oracle,abs(v[0]-scale*(mx*(excitation+passive)+damp*rate)),abs(v[1]),abs(v[2]-scale*damp))
                    if linear:
                        stiff=float(mat.getStiffness());damp=float(mat.getDamping())
                        oracle=max(oracle,abs(v[0]-(stiff*(length-alt)+damp*rate)),abs(v[1]-stiff),abs(v[2]-damp))
    return n,bad,force,dl,dv,oracle
def run():
    assert CLASS.endswith("BadinJawTongueFaceDemo")
    control=LinearAxialMaterial(2.,.5)
    assert law(control,2.,.2,0.,.1)==[4.1,2.,.5]
    assert abs(law(control,2.,.2,1.,.1)[0]-2.1)<1e-12
    a=probe(control,2.,0.);assert a[0]==81 and a[1]==0 and a[2]>0 and a[5]<1e-10
    c=ConstantAxialMuscle()
    a=probe(c,2.,0.);assert a[0]==81 and a[1]==0 and max(a[2:])<1e-10
    print("FORCE_LAW_ANALYTIC_CONTROLS PASS")
    w=PrintWriter(File(OUT,"materials.tsv"))
    try:
        emit(w,["path","bundle","material_class","fibre_index","reference_length_native","generic_rest_native","opt_length_native","max_length_native","max_force_native","comparisons","nonfinite_comparisons","max_force_delta","max_dFdl_delta","max_dFdldot_delta","analytic_error","status"])
        objects=load()
        start=snapshot(objects)
        bundles=[(path,b) for path,c,k,n,e,bs in objects for b in bs]
        assert len(bundles)==32 and sum(len(b.getFibres()) for path,b in bundles)==1804
        for path,b in bundles:
            for i,f in enumerate(b.getFibres()):
                L=float(f.getLength());rest=float(f.getRestLength());m=f.getEffectiveMaterial()
                assert finite(L) and L>0 and finite(rest)
                typ=java_type(m) if m is not None else "NONE"
                before=signature(m) if m is not None else []
                d=dict(before)
                opt=d.get("getOptLength","NA");maximum=d.get("getMaxLength","NA");capacity=d.get("getMaxForce","NA")
                known=typ in ("artisynth.core.materials.ConstantAxialMuscle","artisynth.core.materials.LinearAxialMaterial")
                if known:
                    clone=m.clone()
                    assert clone is not m and java_type(clone)==typ and signature(clone)==before
                    n,bad,F,J,D,err=probe(clone,L,rest)
                    assert signature(m)==before and float(f.getRestLength())==rest
                    status="HELD_NONFINITE" if bad else "HELD_ANALYTIC_MISMATCH" if err>1e-8 else "SOURCE_LAW_REST_INDEPENDENT" if typ.endswith(".ConstantAxialMuscle") and max(F,J,D)<=1e-8 else "REST_DEPENDENT_OR_UNEXPECTED"
                else:
                    # Do not evaluate unknown/stateful laws without a source-reviewed adapter.
                    n,bad,F,J,D,err=0,0,-1.,-1.,-1.,-1.
                    status="HELD_UNREVIEWED_MATERIAL"
                emit(w,[path,name(b),typ,i,L,rest,opt,maximum,capacity,n,bad,F,J,D,err,status])
        after=snapshot(objects)
        assert set(start)==set(after) and max(delta(start[k],after[k]) for k in start)<1e-12
        print("FORCE_LAW_SOURCE_RESET PASS")
    finally:w.close()
try:
    run();quit()
except BaseException as e:
    print("FORCE_LAW_ERROR "+str(type(e))+" "+str(e))
    System.exit(1)
