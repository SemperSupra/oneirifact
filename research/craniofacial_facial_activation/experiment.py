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

def finite(v):return not Double.isNaN(v) and not Double.isInfinite(v)
def avg(v):return sum(v)/len(v) if v else 0.0
def norm(p):return Math.sqrt(sum(x*x for x in p))
def rot(c):
    R=c.getPose().R
    return [float(getattr(R,"m"+str(i)+str(j))) for i in range(3) for j in range(3)]
def angle(a,b):
    # trace(Ra^T Rb), rigid rotation difference in degrees.
    return Math.acos(max(-1.,min(1.,(sum(x*y for x,y in zip(a,b))-1.)/2.)))*180./Math.PI
def displacement(a,b):
    assert len(a)==len(b)
    ds=[norm([x-y for x,y in zip(p,q)]) for p,q in zip(a,b)]
    return max(ds or [0.]),Math.sqrt(avg([d*d for d in ds]))
def collect_bundles(objects):
    result={}
    for path,c,kind,nodes,elems,bundles in objects:
        if kind=="fem":
            ids=set(int(e.getNumber()) for e in elems)
            for b in bundles:
                key=path+"/"+name(b)
                assert key not in result
                result[key]=(b,ids)
    return result
def inspect_bundle(b,ids):
    fibres=list(b.getFibres());desc=list(b.getElements())
    dcount=0;bad=0;nulls=0;desc_invalid=0;endpoints=0;attached=0;unknown=0;lengths=[];forces=[]
    for d in desc:
        e=d.getElement()
        if e is None or int(e.getNumber()) not in ids:
            desc_invalid+=1
            continue
        for ip in range(e.numIntegrationPoints()):
            v=d.getMuscleDirection(ip)
            if v is None:
                nulls+=1;continue
            q=xyz(v);n=norm(q)
            dcount+=1
            if abs(n-1.)>1e-3:bad+=1
    for f in fibres:
        a=f.getFirstPoint();z=f.getSecondPoint()
        assert a is not None and z is not None
        l=float(f.getLength())
        check=norm([x-y for x,y in zip(xyz(a.getPosition()),xyz(z.getPosition()))])
        assert finite(l) and abs(l-check)<1e-6*max(1.,check)
        lengths.append(l)
        for p in (a,z):
            endpoints+=1
            if hasattr(p,"getAttachment"):
                if p.getAttachment() is not None:attached+=1
            else:unknown+=1
    return [len(fibres),len(desc),desc_invalid,dcount,bad,nulls,endpoints,attached,unknown,int(b.getFibresActive()),avg(lengths),min(lengths or [0.]),max(lengths or [0.])]
def run():
    assert CLASS.endswith("BadinJawTongueFaceDemo")
    assert abs(angle([1,0,0,0,1,0,0,0,1],[0,-1,0,1,0,0,0,0,1])-90.)<1e-12
    w=PrintWriter(File(OUT,"activation.tsv"))
    inv=PrintWriter(File(OUT,"bundle-census.tsv"))
    try:
        emit(w,["case","frame","time_s","path","kind","max_motion_native","rms_motion_native","max_vs_authored_native","rms_vs_authored_native","repeat_vs_zyg_native","rigid_rotation_deg"])
        emit(inv,["case","frame","path","bundle","primary_excitation","net_excitation","fibres","element_descriptors","invalid_element_references","non_null_directions","nonunit_directions","null_directions","endpoints","attached_endpoints","unknown_attachment_endpoints","fibres_active","mean_fibre_length_native","min_fibre_length_native","max_fibre_length_native"])
        saved={}
        initial=None
        cases=[("authored",None),("zyg","ZYG"),("zyg_repeat","ZYG"),("oom","OOM"),("tongue","GGP_L")]
        for case,target in cases:
            objects=load()
            start=snapshot(objects)
            if initial is None:initial=start
            else:
                assert set(start)==set(initial)
                assert max(delta(initial[k],start[k]) for k in initial)<1e-7
            rb={path:rot(c) for path,c,kind,n,e,b in objects if kind=="rigid"}
            bundles=collect_bundles(objects)
            assert len(bundles)==32
            chosen=None
            if target:
                hits=[(k,b) for k,(b,ids) in bundles.items() if name(b)==target]
                assert len(hits)==1,(target,len(hits))
                chosen=hits[0][1]
                before=float(chosen.getExcitation())
                assert before<=.8
                chosen.setExcitation(before+.1)
                assert abs(float(chosen.getExcitation())-before-.1)<1e-6
            for frame in range(5):
                if frame:
                    # Three equal increments at the commanded activation,
                    # then release and sample one further increment.
                    if frame==4 and chosen is not None:chosen.setExcitation(before)
                    play(.01);waitForStop()
                t=float(getTime());assert abs(t-.01*frame)<1e-6
                current=snapshot(objects)
                for path,c,kind,n,e,b in objects:
                    mm,rms=displacement(start[path],current[path])
                    diff,drms=(0.,0.) if case=="authored" else displacement(saved["authored",frame][path],current[path])
                    repeat=delta(saved["zyg",frame][path],current[path]) if case=="zyg_repeat" else -1.
                    rotdeg=angle(rb[path],rot(c)) if kind=="rigid" else 0.
                    emit(w,[case,frame,t,path,kind,mm,rms,diff,drms,repeat,rotdeg])
                # All bundle identities and source membership examined at rest
                # and the last held activation step; trial target also each frame.
                for k,(b,ids) in sorted(bundles.items()):
                    if frame in (0,3) or (target and name(b)==target):
                        vals=inspect_bundle(b,ids)
                        emit(inv,[case,frame,k,name(b),float(b.getExcitation()),float(b.getNetExcitation())]+vals)
                if case in ("authored","zyg"):saved[case,frame]=current
            print("FACIAL_ACTIVATION_CASE_COMPLETE "+case+" "+str(getTime()))
    finally:
        w.close();inv.close()
try:
    run()
    quit()
except BaseException as e:
    print("FACIAL_ACTIVATION_ERROR "+str(type(e))+" "+str(e))
    raise
