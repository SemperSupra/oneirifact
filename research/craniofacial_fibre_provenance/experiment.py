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

# Typed source mechanical endpoint provenance, not anatomical insertion.
from artisynth.core.femmodels import FemNode3d, PointFem3dAttachment
from artisynth.core.mechmodels import PointFrameAttachment, PointParticleAttachment
from maspack.matrix import Point3d
def rawpath(c):
    p=[]
    while c is not None:
        p.append((java_type(c),str(c.getName() or c.getNumber()),int(c.getNumber())))
        c=c.getParent()
        assert len(p)<40
    return tuple(reversed(p))
def owner(c,objects):
    p=c
    while p is not None:
        for path,obj,kind,n,e,b in objects:
            if p==obj:return path
        p=p.getParent()
    return "UNRESOLVED:"+java_type(c)
def quant(x):
    assert finite(x)
    return long(round(x*1e10))
def qxyz(p):return tuple(quant(x) for x in xyz(p))
def vector_error(a,b):return Math.sqrt(sum((x-y)**2 for x,y in zip(a,b)))
def node_key(p,objects):
    path=owner(p,objects)
    assert isinstance(p,FemNode3d)
    if path.startswith("UNRESOLVED"):return None
    return (path,int(p.getNumber()),qxyz(p.getRestPosition()))
def stable_endpoint(p,objects,seen=None):
    if seen is None:seen=set()
    if p in seen or len(seen)>=8:return (None,"CYCLE_OR_DEPTH",-1.)
    seen=set(seen);seen.add(p)
    path=owner(p,objects)
    if path.startswith("UNRESOLVED"):return (None,"UNKNOWN_OWNER",-1.)
    if isinstance(p,FemNode3d):
        k=node_key(p,objects)
        return (("FEM_NODE",k) if k is not None else None,"FEM_NODE",0.)
    att=p.getAttachment() if hasattr(p,"getAttachment") else None
    if isinstance(att,PointFem3dAttachment):
        nodes=list(att.getNodes());weights=att.getCoordinates()
        if not nodes or weights.size()!=len(nodes):return (None,"BAD_FEM_WEIGHT_COUNT",-1.)
        data=[];expected=[0.,0.,0.];total=0.
        for i,n in enumerate(nodes):
            if not isinstance(n,FemNode3d):return (None,"UNSUPPORTED_FEM_MASTER",-1.)
            k=node_key(n,objects);v=float(weights.get(i))
            if k is None or not finite(v):return (None,"UNRESOLVED_FEM_MASTER",-1.)
            data.append((k,quant(v)));total+=v
            for z,x in enumerate(xyz(n.getPosition())):expected[z]+=v*x
        err=vector_error(expected,xyz(p.getPosition()))
        if abs(total-1.)>1e-7 or err>1e-6 or len(set(k for k,v in data))!=len(data):
            return (None,"FEM_RECONSTRUCTION_HELD",err)
        return (("FEM_WEIGHTED",path,tuple(sorted(data))),"FEM_WEIGHTED",err)
    if isinstance(att,PointFrameAttachment):
        frame=att.getFrame();location=att.getLocation();master=owner(frame,objects)
        if master.startswith("UNRESOLVED"):return (None,"UNKNOWN_FRAME",-1.)
        q=Point3d(location);q.transform(frame.getPose())
        err=vector_error(xyz(q),xyz(p.getPosition()))
        if err>1e-6:return (None,"FRAME_RECONSTRUCTION_HELD",err)
        return (("RIGID_LOCAL",path,master,qxyz(location)),"RIGID_LOCAL",err)
    if isinstance(att,PointParticleAttachment):
        master=att.getParticle();key,kind,err=stable_endpoint(master,objects,seen)
        if key is None:return (None,"PARTICLE_MASTER_"+kind,err)
        err=vector_error(xyz(master.getPosition()),xyz(p.getPosition()))
        if err>1e-6:return (None,"PARTICLE_RECONSTRUCTION_HELD",err)
        return (("PARTICLE_MASTER",path,key),"PARTICLE_MASTER",err)
    return (None,"UNSUPPORTED:"+java_type(att) if att is not None else "UNATTACHED_NONNODE",-1.)
def controls():
    k=("FEM_WEIGHTED","face",((("face",1,(0,0,0)),quant(.4)),(("face",2,(0,0,0)),quant(.6))))
    l=("FEM_WEIGHTED","face",((("face",1,(0,0,0)),quant(.6)),(("face",2,(0,0,0)),quant(.4))))
    assert k!=l and (k,l)!=(l,k)
    assert quant(.4)==quant(.40000000000001) and quant(.4)!=quant(.400001)
    # A key used by multiple distinct points must be reported ambiguous.
    d={k:set([1,2]),l:set([3])}
    assert sum(int(len(v)>1) for v in d.values())==1
def run():
    assert CLASS.endswith("BadinJawTongueFaceDemo")
    controls();print("PROVENANCE_ANALYTIC_CONTROLS PASS")
    bundle_writer=PrintWriter(File(OUT,"bundles.tsv"));summary_writer=PrintWriter(File(OUT,"summary.tsv"));type_writer=PrintWriter(File(OUT,"endpoint-types.tsv"))
    try:
        emit(bundle_writer,["reload","path","bundle","fibres","raw_path_changed_fibres","resolved_fibres","canonical_changed_fibres","ambiguous_fibres","max_reset_error","max_attachment_reconstruction_error"])
        emit(summary_writer,["reload","bundles","fibres","endpoint_occurrences","distinct_points","resolved_distinct_points","unknown_distinct_points","canonical_keys","ambiguous_keys","ambiguous_distinct_points","raw_path_changed_fibres","canonical_changed_fibres","resolved_fibres","ambiguous_fibres","max_reset_error","max_attachment_reconstruction_error"])
        emit(type_writer,["reload","endpoint_class","status","distinct_points"])
        baseline=None;initial=None
        for reload in range(4):
            objects=load();start=snapshot(objects)
            if initial is None:initial=start
            else:assert set(initial)==set(start) and max(delta(initial[k],start[k]) for k in initial)<1e-7
            bundles=[(path,bundle_item) for path,c,k,n,e,bs in objects for bundle_item in bs]
            assert len(bundles)==32 and sum(len(b.getFibres()) for path,b in bundles)==1804
            points={};keys={};classcounts={};records={}
            for path,bundle in bundles:
                bk=(path,name(bundle));assert bk not in records
                rows=[]
                for f in bundle.getFibres():
                    ends=[]
                    for pt in (f.getFirstPoint(),f.getSecondPoint()):
                        assert pt is not None
                        if pt not in points:
                            key,kind,err=stable_endpoint(pt,objects)
                            points[pt]=(key,kind,err,rawpath(pt),xyz(pt.getPosition()))
                            classcounts[(java_type(pt),kind)]=classcounts.get((java_type(pt),kind),0)+1
                            if key is not None:keys.setdefault(key,set()).add(pt)
                        ends.append(pt)
                    rows.append(tuple(ends))
                records[bk]=rows
            ambiguous=set(k for k,v in keys.items() if len(v)>1)
            unknown=sum(int(v[0] is None) for v in points.values())
            cur={}
            for bk,rows in records.items():cur[bk]=[(points[a],points[z]) for a,z in rows]
            if baseline is None:baseline=cur
            assert set(cur)==set(baseline)
            totals=[0,0,0,0];mr=0.;me=0.
            for bk,rows in sorted(cur.items()):
                old=baseline[bk];assert len(old)==len(rows)
                raw=0;changed=0;resolved=0;amb=0;reset=0.;err=0.
                for prev,now in zip(old,rows):
                    raw+=int(any(x[3]!=y[3] for x,y in zip(prev,now)))
                    known=all(x[0] is not None and y[0] is not None for x,y in zip(prev,now))
                    if known:
                        resolved+=1;changed+=int(any(x[0]!=y[0] for x,y in zip(prev,now)))
                    amb+=int(any(x[0] in ambiguous for x in now if x[0] is not None))
                    reset=max(reset,max(vector_error(x[4],y[4]) for x,y in zip(prev,now)))
                    err=max(err,max(max(0.,x[2]) for x in now))
                emit(bundle_writer,[reload,bk[0],bk[1],len(rows),raw,resolved,changed,amb,reset,err])
                totals=[a+z for a,z in zip(totals,[raw,changed,resolved,amb])];mr=max(mr,reset);me=max(me,err)
            for (typ,kind),count in sorted(classcounts.items()):emit(type_writer,[reload,typ,kind,count])
            emit(summary_writer,[reload,32,1804,3608,len(points),len(points)-unknown,unknown,len(keys),len(ambiguous),sum(len(keys[k]) for k in ambiguous)]+totals+[mr,me])
            print("PROVENANCE_RELOAD "+str(reload)+" raw_changed "+str(totals[0])+" canonical_changed "+str(totals[1])+" unknown "+str(unknown)+" ambiguous "+str(len(ambiguous)))
    finally:
        bundle_writer.close();summary_writer.close();type_writer.close()
try:
    run();quit()
except BaseException as e:
    print("PROVENANCE_RUNTIME_ERROR "+str(type(e))+" "+str(e))
    System.exit(1)
