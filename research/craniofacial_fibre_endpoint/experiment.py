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
# Ordered fibre endpoint ownership is mechanical evidence, not anatomical
# muscle origin/insertion identification. No individual point coordinates leave memory.
def component_path(c):
    # Preserve the original raw path. Separately compare the root-relative
    # path including class and number at each actual hierarchy level.
    names=[];relative=[]
    while c is not None:
        label=str(c.getName() or c.getNumber())
        names.append(label)
        parent=c.getParent()
        if parent is not None:
            relative.append((java_type(c),label,int(c.getNumber())))
        c=parent
        assert len(names)<40
    return ("/".join(reversed(names)),tuple(reversed(relative)))
def classify(c,objects):
    p=c
    while p is not None:
        for path,obj,kind,n,e,b in objects:
            if p==obj:return path
        p=p.getParent()
    return "UNRESOLVED:"+java_type(c)
def endpoint(p,objects):
    owner=classify(p,objects)
    a=p.getAttachment() if hasattr(p,"getAttachment") else None
    if a is None:
        return (owner,"UNATTACHED_DYNAMIC" if p.isDynamic() else "UNATTACHED_FIXED","NONE")
    masters=sorted(classify(m,objects) for m in a.getMasters())
    return (owner,java_type(a),";".join(masters) if masters else "UNRESOLVED:NO_MASTER")
def audit_bundle(path,bundle,objects,frame,case,t,prior,rows,edges):
    fibres=list(bundle.getFibres())
    pairs={};sig=[];lengths=[];diff=[];zero=0;badrest=0;err=0.;unresolved=0
    key=(path,name(bundle))
    for f in fibres:
        a=f.getFirstPoint();b=f.getSecondPoint()
        assert a is not None and b is not None
        aclass=endpoint(a,objects);bclass=endpoint(b,objects)
        pair=aclass+bclass
        pairs[pair]=pairs.get(pair,0)+1
        unresolved+=int(any("UNRESOLVED:" in z for z in aclass))+int(any("UNRESOLVED:" in z for z in bclass))
        q=xyz(a.getPosition());r=xyz(b.getPosition())
        ap,ar=component_path(a);bp,br=component_path(b)
        sig.append((ap,bp,ar,br,pair,q,r))
        independent=Math.sqrt(sum((x-y)**2 for x,y in zip(q,r)))
        native=float(f.getLength());rest=float(f.getRestLength())
        assert finite(native) and native>=0 and finite(rest)
        err=max(err,abs(native-independent)/max(1e-8,native,independent))
        lengths.append(native);zero+=int(native<=1e-8);badrest+=int(rest<=1e-8)
    assert err<1e-6 and sum(pairs.values())==len(fibres)
    if frame==0:prior[key]=lengths
    else:
        assert len(prior[key])==len(lengths)
        diff=[x-y for x,y in zip(lengths,prior[key])]
    rms=Math.sqrt(sum(x*x for x in diff)/max(1,len(diff)))
    ex=float(bundle.getExcitation());net=float(bundle.getNetExcitation())
    assert finite(ex) and finite(net)
    emit(rows,[case,frame,t,path,name(bundle),len(fibres),len(fibres) if bundle.getFibresActive() else 0,unresolved,zero,badrest,min(lengths or [0.]),max(lengths or [0.]),sum(lengths)/max(1,len(lengths)),rms,err,ex,net])
    for pair,count in sorted(pairs.items()):
        emit(edges,[case,frame,t,path,name(bundle)]+list(pair)+[count])
    return sig
def topology_compare(w,case,frame,scope,key,old,new):
    # Compare each ordered fibre, not sorted endpoint sets. Coordinates
    # only compare across reloads at reset; never export individual positions.
    count_delta=abs(len(old)-len(new))
    raw=0;relative=0;pair=0;max_reset=0.
    for a,b in zip(old,new):
        raw+=int(a[0:2]!=b[0:2])
        relative+=int(a[2:4]!=b[2:4])
        pair+=int(a[4]!=b[4])
        if scope=="reload":
            for i in (5,6):
                max_reset=max(max_reset,delta([a[i]],[b[i]]))
    emit(w,[case,frame,scope,key[0],key[1],len(old),len(new),count_delta,raw,relative,pair,max_reset if scope=="reload" else -1.])
    # Root-label-only drift is reported explicitly, not treated as proof
    # of changed endpoints. Relative identity, masters and reset must agree.
    return count_delta==0 and relative==0 and pair==0 and (max_reset<1e-7 if scope=="reload" else raw==0)
def run():
    assert CLASS.endswith("BadinJawTongueFaceDemo")
    q=PrintWriter(File(OUT,"elements.tsv"));m=PrintWriter(File(OUT,"cases.tsv"))
    rows=PrintWriter(File(OUT,"fibres.tsv"));edges=PrintWriter(File(OUT,"endpoint_pairs.tsv"));topo=PrintWriter(File(OUT,"topology.tsv"))
    try:
        emit(q,["case","frame","time_s","path","element_class","elements","integration_points","nonpositive_points","min_detF","max_detF","volume_ratio","independent_checks","max_relative_native_det_error"])
        emit(m,["case","last_time_s","status","min_detF","nonpositive_points"])
        emit(rows,["case","frame","time_s","path","bundle","fibres","active_fibres","unresolved_endpoints","zero_length","nonpositive_rest_length","min_length_native","max_length_native","mean_length_native","rms_length_change_native","max_relative_length_error","primary_excitation","net_excitation"])
        emit(edges,["case","frame","time_s","path","bundle","first_owner","first_attachment","first_masters","second_owner","second_attachment","second_masters","fibres"])
        emit(topo,["case","frame","scope","path","bundle","baseline_fibres","current_fibres","count_delta","raw_path_changes","relative_identity_changes","pair_changes","max_endpoint_reset_error_native"])
        initial=None;baseline=None
        for case,target in [("authored",None),("zyg","ZYG"),("oom","OOM"),("ggp","GGP_L")]:
            objects=load();root().setMaxStepSize(.002);start=snapshot(objects)
            if initial is None:initial=start
            else:assert set(initial)==set(start) and max(delta(initial[k],start[k]) for k in initial)<1e-7
            bundles=[(path,b) for path,c,k,n,e,bs in objects for b in bs]
            assert len(bundles)==32 and sum(len(b.getFibres()) for path,b in bundles)==1804
            hits=[b for path,b in bundles if name(b)==target]
            assert len(hits)==(0 if target is None else 1)
            for b in hits:
                assert abs(float(b.getExcitation()))<1e-8
                b.setExcitation(.1)
            prepared=prepare(objects);prior={};minimum=1e100;badtotal=0;last=0.;status="POSITIVE_SAMPLED_COMPLETED";case_baseline=None
            for frame in range(5):
                if frame:
                    if frame==4:
                        for b in hits:b.setExcitation(0.)
                    play(.01);waitForStop()
                t=float(getTime())
                if abs(t-frame*.01)>1e-7:status="HELD_SOLVER_STOPPED";break
                last=t;mn,bad=inspect(prepared,q,case,frame);minimum=min(minimum,mn);badtotal+=bad
                sig={}
                for path,b in bundles:
                    key=(path,name(b));assert key not in sig
                    sig[key]=audit_bundle(path,b,objects,frame,case,t,prior,rows,edges)
                if case_baseline is None:case_baseline=sig
                assert set(sig)==set(case_baseline)
                within=[topology_compare(topo,case,frame,"within",k,case_baseline[k],sig[k]) for k in sorted(sig)]
                if frame==0:
                    if baseline is None:baseline=sig
                    assert set(sig)==set(baseline)
                    reload=[topology_compare(topo,case,frame,"reload",k,baseline[k],sig[k]) for k in sorted(sig)]
                    print("FIBRE_RELOAD_SCREEN "+case+" "+str(all(reload)))
                if not all(within):
                    status="HELD_TOPOLOGY_CHANGED";break
                if bad:status="HELD_NONPOSITIVE_DETERMINANT";break
            emit(m,[case,last,status,minimum,badtotal])
            print("FIBRE_ENDPOINT_CASE "+case+" "+status+" "+str(last))
    finally:
        q.close();m.close();rows.close();edges.close();topo.close()
try:
    run();quit()
except BaseException as e:
    print("FIBRE_ENDPOINT_ERROR "+str(type(e))+" "+str(e))
    System.exit(1)
