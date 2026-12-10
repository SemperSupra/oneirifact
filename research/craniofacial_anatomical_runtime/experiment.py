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
def run():
    w=PrintWriter(File(OUT,"runtime.tsv"))
    try:
        emit(w,["record","case","path","class_or_kind","nodes","elements","bundles","value","detail"])
        prior_start=None
        prior_end=None
        target_path=None
        target_index=None
        for case in ["authored","activation_trial"]:
            objects=load()
            print("ANATOMY_STAGE snapshot "+case)
            start=snapshot(objects)
            if prior_start is not None:
                assert set(start)==set(prior_start)
                assert max(delta(start[k],prior_start[k]) for k in start)<1e-7
            for path,c,kind,nodes,elems,bundles in objects:
                emit(w,["component",case,path,java_type(c),len(nodes),len(elems),len(bundles),0,kind])
                for i,b in enumerate(bundles):
                    emit(w,["bundle",case,path+"/"+str(i),name(b),0,0,0,float(b.getExcitation()),"initial"])
            if case=="authored":
                choices=[]
                for path,c,kind,nodes,elems,bundles in objects:
                    for i,b in enumerate(bundles):
                        e=float(b.getExcitation())
                        if e<=.8:
                            n=name(b).lower()
                            priority=0 if ("zygom" in n or "orbicular" in n) else 1
                            choices.append((priority,path,i))
                if choices:
                    chosen=sorted(choices)[0]
                    target_path,target_index=chosen[1],chosen[2]
            else:
                if target_path is not None:
                    bundle=[o for o in objects if o[0]==target_path][0][5][target_index]
                    before=float(bundle.getExcitation())
                    bundle.setExcitation(before+.1)
                    actual=float(bundle.getExcitation())
                    assert abs(actual-(before+.1))<1e-6
                    emit(w,["activation",case,target_path+"/"+str(target_index),name(bundle),0,0,0,actual,"before="+str(before)])
            print("ANATOMY_STAGE advance "+case)
            play(0.01)
            waitForStop()
            t=float(getTime())
            assert abs(t-.01)<1e-6,("time advance",t)
            end=snapshot(objects)
            for path,c,kind,nodes,elems,bundles in objects:
                movement=delta(start[path],end[path])
                emit(w,["motion",case,path,kind,len(nodes),len(elems),len(bundles),movement,"max displacement in native model units"])
                if prior_end is not None:
                    response=delta(prior_end[path],end[path])
                    emit(w,["difference",case,path,kind,len(nodes),len(elems),len(bundles),response,"authored vs activation trial"])
            if case=="activation_trial" and target_path is not None:
                b=[o for o in objects if o[0]==target_path][0][5][target_index]
                emit(w,["activation_final",case,target_path+"/"+str(target_index),name(b),0,0,0,float(b.getExcitation()),"post-step"])
            emit(w,["time",case,"root",CLASS,0,0,0,t,"actual advance"])
            prior_start=start
            prior_end=end
        emit(w,["complete","both","root",CLASS,0,0,0,1,"raw coordinates retained only in process"])
    finally:
        w.close()
try:
    run()
    quit()
except BaseException as e:
    print("ANATOMY_SCRIPT_ERROR "+str(type(e))+" "+str(e))
    raise
