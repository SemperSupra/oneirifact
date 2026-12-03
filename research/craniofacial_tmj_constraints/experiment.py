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


from artisynth.core.mechmodels import BodyConnector
def finite(v):return not Double.isNaN(v) and not Double.isInfinite(v)
def norm(a):return Math.sqrt(sum(v*v for v in a))
def sub(a,b):return [x-y for x,y in zip(a,b)]
def rotation(R):return [float(getattr(R,"m"+str(i)+str(j))) for i in range(3) for j in range(3)]
def angle(a,b):return Math.acos(max(-1.,min(1.,(sum(x*y for x,y in zip(a,b))-1.)/2.)))*180./Math.PI
def scan(c,path,out,depth=0):
    assert depth<32
    if isinstance(c,BodyConnector):
        out.append((path,c));return
    if isinstance(c,(FemModel3d,RigidBody)):return
    if isinstance(c,CompositeComponent):
        for i in range(c.numComponents()):
            q=c.get(i);scan(q,path+"/"+str(i)+":"+name(q),out,depth+1)
def body(b):return "WORLD" if b is None else name(b)
def run():
    assert CLASS.endswith("JawHyoidFemMuscleTongue")
    w=PrintWriter(File(OUT,"constraints.tsv"));m=PrintWriter(File(OUT,"cases.tsv"));e=PrintWriter(File(OUT,"exciter-targets.tsv"))
    try:
        emit(w,["case","frame","time_s","connector","type","body_a","body_b","enabled","bilateral","unilateral","engaged_unilateral","frame_gap_native","frame_c_motion_native","frame_d_motion_native","frame_relative_rotation_deg","frame_c_rotation_deg","frame_d_rotation_deg","jaw_translation_native","jaw_rotation_deg"])
        emit(m,["case","status","last_time_s","command_peak","max_step_s","source_connector_count"])
        emit(e,["case","exciter","target","target_class","gain"])
        initial=None
        for case in ("authored","bilateral_open","bilateral_open_repeat"):
            objects=load()
            root().setMaxStepSize(.002)
            jaw=find("models/jawmodel")
            mandible=find("models/jawmodel/rigidBodies/jaw")
            assert jaw is not None and mandible is not None
            conn=[];scan(jaw,"jawmodel",conn)
            chosen=[(path,c) for path,c in conn if name(c) in ("LTMJ","RTMJ")]
            assert len(chosen)==2 and set(name(c) for _,c in chosen)==set(["LTMJ","RTMJ"]),("connector names",[name(c) for _,c in conn])
            for _,c in chosen:
                assert mandible in [c.getBodyA(),c.getBodyB()]
            opener=find("models/jawmodel/exciters/bi_open")
            assert opener is not None and name(opener)=="bi_open"
            before=float(opener.getExcitation());assert before<=.8
            for i in range(opener.numTargets()):
                t=opener.getTarget(i)
                emit(e,[case,name(opener),name(t),java_type(t),float(opener.getGain(i))])
            assert opener.numTargets()>0
            x0=xyz(mandible.getPose().p);r0=rotation(mandible.getPose().R)
            starts={name(c):(xyz(c.getCurrentTCW().p),xyz(c.getCurrentTDW().p),rotation(c.getCurrentTCW().R),rotation(c.getCurrentTDW().R)) for _,c in chosen}
            census=[(name(c),java_type(c),body(c.getBodyA()),body(c.getBodyB()),int(c.numBilateralConstraints()),int(c.numUnilateralConstraints())) for _,c in sorted(chosen)]
            if initial is None:initial=(x0,r0,starts,census)
            else:
                assert census==initial[3] and norm(sub(x0,initial[0]))<1e-7
                for n,z in starts.items():
                    assert norm(sub(z[0],initial[2][n][0]))<1e-7 and norm(sub(z[1],initial[2][n][1]))<1e-7
            command=before if case=="authored" else before+.1
            opener.setExcitation(command)
            assert abs(float(opener.getExcitation())-command)<1e-8
            status="COMPLETE";last=0.
            for f in range(5):
                if f:
                    if f==4:opener.setExcitation(before)
                    play(.01);waitForStop()
                t=float(getTime())
                if abs(t-f*.01)>1e-7:
                    status="HELD_SOLVER_STOPPED";break
                last=t
                xx=xyz(mandible.getPose().p);rr=rotation(mandible.getPose().R)
                for _,c in sorted(chosen):
                    n=name(c);C=c.getCurrentTCW();D=c.getCurrentTDW()
                    cp=xyz(C.p);dp=xyz(D.p);cr=rotation(C.R);dr=rotation(D.R)
                    base=starts[n]
                    vals=[norm(sub(cp,dp)),norm(sub(cp,base[0])),norm(sub(dp,base[1])),angle(cr,dr),angle(base[2],cr),angle(base[3],dr),norm(sub(xx,x0)),angle(r0,rr)]
                    assert all(finite(v) for v in vals)
                    emit(w,[case,f,t,n,java_type(c),body(c.getBodyA()),body(c.getBodyB()),int(c.isEnabled()),int(c.numBilateralConstraints()),int(c.numUnilateralConstraints()),int(c.numEngagedUnilateralConstraints())]+vals)
            emit(m,[case,status,last,command,.002,len(conn)])
            print("TMJ_CONSTRAINT_CASE "+case+" "+status+" "+str(last))
    finally:
        w.close();m.close();e.close()
try:
    run()
    quit()
except BaseException as ex:
    print("TMJ_CONSTRAINT_ERROR "+str(type(ex))+" "+str(ex))
    raise
