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


from artisynth.core.mechmodels import MechSystemSolver
STEP=float(System.getenv("ONEIRIFACT_BILATERAL_STEP"))
def run():
    assert CLASS.endswith("BadinJawTongueFaceDemo")
    assert STEP in (.0005,.00025)
    w=PrintWriter(File(OUT,"elements.tsv")); meta=PrintWriter(File(OUT,"cases.tsv")); obs=PrintWriter(File(OUT,"response.tsv")); ctrl=PrintWriter(File(OUT,"controls.tsv"))
    try:
        emit(w,["case","frame","time_s","path","element_class","elements","integration_points","nonpositive_points","min_detF","max_detF","volume_ratio","independent_checks","max_relative_native_det_error"])
        emit(meta,["case","left","right","step","integrator","status","last_time_s","min_detF","nonpositive_points"])
        emit(obs,["case","frame","time_s","path","nodes","rms_from_initial","rms_vs_rest","rms_interaction","rms_left","rms_right","rms_additive"])
        emit(ctrl,["case","frame","time_s","bundle","command","primary_excitation","net_excitation"])
        initial=None; saved={}; complete={}
        for case,left,right in [("rest",0.,0.),("left",.025,0.),("right",0.,.075),("both",.025,.075)]:
            objects=load()
            root().setMaxStepSize(STEP);assert abs(float(root().getMaxStepSize())-STEP)<1e-10
            mech=find("models/jawmodel");assert mech is not None
            assert str(mech.getIntegrator())=="ConstrainedBackwardEuler"
            mech.setIntegrator(MechSystemSolver.Integrator.Trapezoidal);assert str(mech.getIntegrator())=="Trapezoidal"
            start=snapshot(objects)
            if initial is None:initial=start
            else:assert set(initial)==set(start) and max(delta(initial[k],start[k]) for k in initial)<1e-7
            targets={}
            for key,level in (("GGP_L",left),("GGP_R",right)):
                hits=[b for o in objects for b in o[5] if name(b)==key and o[2]=="fem" and name(o[1])=="tongue"]
                assert len(hits)==1,("target identity",key,len(hits))
                targets[key]=(hits[0],level);assert abs(float(hits[0].getExcitation()))<1e-8
                hits[0].setExcitation(level if key=="GGP_L" else 0.)
            prepared=prepare(objects);minimum=1e100;badtotal=0;last=0.;status="POSITIVE_SAMPLED_COMPLETED"
            for frame in range(4):
                if frame:
                    if frame==3:
                        for b,level in targets.values():b.setExcitation(0.)
                    play(.01);waitForStop()
                    if frame==1:
                        b,level=targets["GGP_R"];b.setExcitation(level)
                t=float(getTime())
                if abs(t-frame*.01)>1e-7:status="HELD_SOLVER_STOPPED";break
                last=t;mn,bad=inspect(prepared,w,case,frame);minimum=min(minimum,mn);badtotal+=bad
                now=snapshot(objects);saved[case,frame]=now
                for path,v in sorted(now.items()):
                    mm,rr=dist_stats(start[path],v)
                    r=saved.get(("rest",frame));lr=saved.get(("left",frame));rt=saved.get(("right",frame))
                    dr=dist_stats(r[path],v)[1] if r else -1.
                    interaction=dl=drt=additive=-1.
                    if case=="both" and r and lr and rt:
                        a=r[path];b=lr[path];c=rt[path]
                        pred=[[y+z-x for x,y,z in zip(pa,pb,pc)] for pa,pb,pc in zip(a,b,c)]
                        interaction=dist_stats(pred,v)[1];dl=dist_stats(a,b)[1];drt=dist_stats(a,c)[1];additive=dist_stats(a,pred)[1]
                    emit(obs,[case,frame,t,path,len(v),rr,dr,interaction,dl,drt,additive])
                for key,(b,level) in sorted(targets.items()):
                    command=level if frame<=2 and (key=="GGP_L" or frame>=1) else 0.;actual=float(b.getExcitation());net=float(b.getNetExcitation())
                    assert abs(actual-command)<1e-7 and finite(net)
                    emit(ctrl,[case,frame,t,key,command,actual,net])
                if bad:status="HELD_NONPOSITIVE_DETERMINANT";break
            emit(meta,[case,left,right,STEP,"Trapezoidal",status,last,minimum,badtotal])
            print("BILATERAL_CASE "+case+" "+status+" "+str(last)+" "+str(minimum))
    finally:
        w.close();meta.close();obs.close();ctrl.close()
try:
    run();quit()
except BaseException as e:
    print("BILATERAL_RUNTIME_ERROR "+str(type(e))+" "+str(e))
    System.exit(1)
