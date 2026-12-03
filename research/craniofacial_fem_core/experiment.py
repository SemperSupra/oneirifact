# ArtisynthScript: "Oneirifact core FEM muscle witness"
# Embedded Jython can lack the standard library. Use only its builtins and JVM
# APIs. Independent CPython reads the raw tables and checks the original gates.
from java.lang import System, Math, Double
from java.io import PrintWriter, File
OUT=System.getenv("ONEIRIFACT_FEM_EVIDENCE")
CLASS="artisynth.demos.tutorial.ToyMuscleFem"
def emit(w,values):
    w.println(",".join([str(v) for v in values]))
def point(p):
    return [float(p.x),float(p.y),float(p.z)]
def snap(fem):
    rows=[]
    for n in fem.getNodes():
        p=point(n.getPosition())
        assert all(not Double.isNaN(v) and not Double.isInfinite(v) for v in p)
        rows.append([int(n.getNumber()),int(n.isDynamic())]+p)
    return rows
def run():
    assert OUT is not None
    nw=PrintWriter(File(OUT,"nodes.csv"))
    ew=PrintWriter(File(OUT,"elements.csv"))
    bw=PrintWriter(File(OUT,"bundles.csv"))
    try:
        emit(nw,["case","frame","time","id","dynamic","x","y","z"])
        emit(ew,["case","id","n0","n1","n2","n3","n4","n5","n6","n7"])
        emit(bw,["case","id","excitation"])
        for case,excitation in [("passive",0.0),("active",0.15),("repeat",0.15)]:
            loadModel(CLASS)
            fem=find("models/mech/models/fem")
            assert fem is not None,"Upstream tutorial FEM path absent"
            bundles=list(fem.getMuscleBundles())
            assert len(bundles)==12
            before=snap(fem)
            elems=list(fem.getElements())
            assert len(before)>100 and len(elems)>50
            for e in elems:
                ids=[int(n.getNumber()) for n in e.getNodes()]
                assert len(ids)==8
                emit(ew,[case,int(e.getNumber())]+ids)
            for i,b in enumerate(bundles):
                b.setExcitation(excitation if i%3==2 else 0.0)
                emit(bw,[case,int(b.getNumber()),float(b.getExcitation())])
            assert abs(float(getTime()))<1e-8
            for row in before:emit(nw,[case,0,0.0]+row)
            for k in range(5):
                play(0.02)
                waitForStop()
                t=float(getTime())
                assert abs(t-(k+1)*0.02)<1e-6,("simulation did not advance",t,k)
                for row in snap(fem):emit(nw,[case,k+1,t]+row)
            nw.flush()
            ew.flush()
            bw.flush()
            print("FEM_CASE_COMPLETE "+case+" "+str(getTime()))
    finally:
        nw.close()
        ew.close()
        bw.close()
    print("FEM_RAW_TABLES_COMPLETE")
run()
quit()
