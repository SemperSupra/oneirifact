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
def audit(objects,w,case,frame):
    for path,c,kind,nodes,elems,bundles in objects:
        if kind!="fem":
            continue
        groups={}
        for e in elems:
            key=java_type(e)
            if key not in groups:
                groups[key]={"elements":0,"points":0,"badrest":0,"badcurrent":0,"badrest_e":0,"badcurrent_e":0,"unsupported":0,"max_rel_native_error":0.0,"rvol":0.0,"cvol":0.0,"minratio":None,"maxratio":None,"minvr":None,"maxvr":None}
            s=groups[key];s["elements"]+=1
            if str(e.getElementClass())!="VOLUMETRIC":
                s["unsupported"]+=1
                continue
            en=e.getNodes()
            r=[xyz(n.getLocalRestPosition()) for n in en]
            x=[xyz(n.getLocalPosition()) for n in en]
            ips=e.getIntegrationPoints()
            nip=e.numIntegrationPoints()
            assert 0<nip<=len(ips)
            rv=0.0;cv=0.0;br=0;bc=0
            for k in range(nip):
                ip=ips[k];g=[xyz(v) for v in ip.getGNs()]
                assert len(g)==len(en)
                jr=determinant(jacobian(r,g));jc=determinant(jacobian(x,g))
                mr=Matrix3d();mc=Matrix3d()
                ip.computeRestJacobian(mr,en);ip.computeJacobian(mc,en)
                nr=float(mr.determinant());nc=float(mc.determinant())
                weight=float(ip.getWeight())
                assert all(finite(v) for v in [jr,jc,nr,nc,weight])
                # Absolute denominator guard accommodates exact-zero native values.
                err=max(abs(jr-nr)/max(abs(jr),abs(nr),1e-12),abs(jc-nc)/max(abs(jc),abs(nc),1e-12))
                s["max_rel_native_error"]=max(s["max_rel_native_error"],err)
                s["points"]+=1
                if jr<=0:br+=1
                if jc<=0:bc+=1
                rv+=weight*jr;cv+=weight*jc
                if jr>1e-14:
                    ratio=jc/jr
                    s["minratio"]=ratio if s["minratio"] is None else min(s["minratio"],ratio)
                    s["maxratio"]=ratio if s["maxratio"] is None else max(s["maxratio"],ratio)
            s["badrest"]+=br;s["badcurrent"]+=bc
            s["badrest_e"]+=int(br>0);s["badcurrent_e"]+=int(bc>0)
            s["rvol"]+=rv;s["cvol"]+=cv
            if rv>1e-14:
                vr=cv/rv
                s["minvr"]=vr if s["minvr"] is None else min(s["minvr"],vr)
                s["maxvr"]=vr if s["maxvr"] is None else max(s["maxvr"],vr)
        for key,s in sorted(groups.items()):
            # Aggregate by compartment and native element type; never export nodes.
            emit(w,[case,frame,float(getTime()),path,key,s["elements"],s["points"],s["unsupported"],s["badrest"],s["badcurrent"],s["badrest_e"],s["badcurrent_e"],s["rvol"],s["cvol"],s["minratio"],s["maxratio"],s["minvr"],s["maxvr"],s["max_rel_native_error"]])

def sampled_min(objects):
    minimum=None;bad=0;elements=0;points=0
    for path,c,kind,nodes,elems,bundles in objects:
        if kind!="fem":continue
        for e in elems:
            elements+=1;en=e.getNodes()
            r=[xyz(n.getLocalRestPosition()) for n in en]
            x=[xyz(n.getLocalPosition()) for n in en]
            for ip in list(e.getIntegrationPoints())[:e.numIntegrationPoints()]:
                g=[xyz(v) for v in ip.getGNs()]
                jr=determinant(jacobian(r,g));jc=determinant(jacobian(x,g))
                assert finite(jr) and finite(jc) and jr>0
                ratio=jc/jr
                minimum=ratio if minimum is None else min(minimum,ratio)
                bad+=int(jc<=0);points+=1
    assert elements==740 and points==5920
    return minimum,bad
def run():
    assert CLASS.endswith("JawHyoidFemMuscleTongue")
    w=PrintWriter(File(OUT,"elements.tsv")); meta=PrintWriter(File(OUT,"cases.tsv"))
    try:
        emit(w,["case","frame","time_s","path","element_class","elements","integration_points","unsupported","rest_nonpositive_points","current_nonpositive_points","rest_nonpositive_elements","current_nonpositive_elements","rest_signed_quadrature_volume","current_signed_quadrature_volume","min_detF","max_detF","min_element_volume_ratio","max_element_volume_ratio","max_relative_native_det_error"])
        emit(meta,["case","max_step_s","sample_interval_s","target","last_completed_time_s","status","minimum_sampled_detF","nonpositive_points","peak_activation"])
        for case,step,interval,ramp in [("abrupt_original",.01,.01,False),("abrupt_002",.002,.002,False),("abrupt_001",.001,.001,False),("ramp_001",.001,.001,True)]:
            objects=load()
            root().setMaxStepSize(step)
            assert abs(float(root().getMaxStepSize())-step)<1e-10
            matches=[b for o in objects for b in o[5] if name(b)=="GGP_L"]
            assert len(matches)==1
            b=matches[0];before=float(b.getExcitation());assert abs(before)<1e-8
            if not ramp:b.setExcitation(.1)
            minratio,bad=sampled_min(objects);minimum=minratio;badtotal=bad
            audit(objects,w,case,0)
            last=0.;peak=float(b.getExcitation());status="POSITIVE_SAMPLED_COMPLETED"
            if bad:status="HELD_INITIAL_INVERSION"
            else:
                for k in range(1,int(round(.02/interval))+1):
                    if ramp:b.setExcitation(.1*min(1.,k*interval/.01))
                    peak=max(peak,float(b.getExcitation()))
                    play(interval);waitForStop()
                    t=float(getTime())
                    if abs(t-k*interval)>1e-7:
                        status="HELD_SOLVER_STOPPED"
                        break
                    last=t
                    mn,nbad=sampled_min(objects);minimum=min(minimum,mn);badtotal+=nbad
                    audit(objects,w,case,k)
                    if nbad:
                        status="HELD_NONPOSITIVE_DETERMINANT"
                        break
            emit(meta,[case,step,interval,"GGP_L",last,status,minimum,badtotal,peak])
            print("TONGUE_INVERSION_CASE "+case+" "+status+" "+str(last)+" "+str(minimum))
    finally:
        w.close();meta.close()
try:
    run()
    quit()
except BaseException as e:
    print("TONGUE_INVERSION_ERROR "+str(type(e))+" "+str(e))
    raise
