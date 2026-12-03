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

from artisynth.core.mechmodels import PointAttachment
def component_path(c):
    names=[];limit=0
    while c is not None:
        names.append(str(c.getName() or c.getNumber()));c=c.getParent();limit+=1
        assert limit<40
    return "/".join(reversed(names))
def classify(c,objects):
    p=c
    while p is not None:
        for path,obj,kind,n,e,b in objects:
            if p==obj:return path
        p=p.getParent()
    return "UNRESOLVED:"+java_type(c)
def attachment_row(n,objects):
    att=n.getAttachment()
    if att is None:return ("NONE",[])
    return (java_type(att),[classify(m,objects) for m in att.getMasters()])
def run():
    assert CLASS.endswith("BadinJawTongueFaceDemo")
    n=PrintWriter(File(OUT,"nodes.tsv"));e=PrintWriter(File(OUT,"edges.tsv"));b=PrintWriter(File(OUT,"bundles.tsv"));m=PrintWriter(File(OUT,"motion.tsv"))
    try:
        emit(n,["frame","time_s","path","kind","nodes","elements","bundles","attached_nodes","dynamic_nodes"])
        emit(e,["frame","source","target","attachment_class","master_occurrences"])
        emit(b,["frame","path","bundle","fibres","active_fibres","element_descriptors","unresolved_element_refs","endpoint_attachment_occurrences","primary_excitation"])
        emit(m,["frame","time_s","path","rms_motion_native","max_motion_native"])
        objects=load();root().setMaxStepSize(.002);start=snapshot(objects)
        targets=[x for o in objects for x in o[5] if name(x)=="OOM"];assert len(targets)==1
        targets[0].setExcitation(.1)
        baseline=None
        for frame in range(5):
            if frame:
                if frame==4:targets[0].setExcitation(0.)
                play(.01);waitForStop()
            assert abs(float(getTime())-frame*.01)<1e-7
            now=snapshot(objects);signature=[]
            for path,c,kind,nodes,elems,bundles in objects:
                attached=sum(int(z.getAttachment() is not None) for z in nodes)
                dynamic=sum(int(z.isDynamic()) for z in nodes)
                emit(n,[frame,float(getTime()),path,kind,len(nodes),len(elems),len(bundles),attached,dynamic])
                counts={}
                for z in nodes:
                    typ,masters=attachment_row(z,objects)
                    if typ!="NONE":
                        if not masters:masters=["UNRESOLVED:NO_MASTER"]
                        for target in masters:counts[(target,typ)]=counts.get((target,typ),0)+1
                for (target,typ),count in sorted(counts.items()):
                    emit(e,[frame,path,target,typ,count]);signature.append((path,target,typ,count))
                ids=set(int(x.getNumber()) for x in elems)
                for x in bundles:
                    fibres=list(x.getFibres());desc=list(x.getElements())
                    unresolved=sum(int(d.getElement() is None or int(d.getElement().getNumber()) not in ids) for d in desc)
                    endpoints=[p for f in fibres for p in (f.getFirstPoint(),f.getSecondPoint())]
                    assert all(p is not None for p in endpoints)
                    ep=sum(int(hasattr(p,"getAttachment") and p.getAttachment() is not None) for p in endpoints)
                    emit(b,[frame,path,name(x),len(fibres),len(fibres) if x.getFibresActive() else 0,len(desc),unresolved,ep,float(x.getExcitation())])
                    signature.append((path,name(x),len(fibres),len(desc),unresolved,ep))
                mx,rms=dist_stats(start[path],now[path]);emit(m,[frame,float(getTime()),path,rms,mx])
            if baseline is None:baseline=signature
            else:assert signature==baseline,"Attachment or membership topology changed"
        print("INTERNAL_GRAPH_COMPLETE 5")
    finally:
        n.close();e.close();b.close();m.close()
try:
    run();quit()
except BaseException as ex:
    print("INTERNAL_GRAPH_ERROR "+str(type(ex))+" "+str(ex));raise
