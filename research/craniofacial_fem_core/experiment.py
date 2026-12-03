# ArtisynthScript: "Oneirifact core FEM muscle witness"
# Original adapter to the upstream synthetic tutorial. No anatomy model assets.
import os, json, math, traceback
from java.lang import System
OUT=os.environ["ONEIRIFACT_FEM_EVIDENCE"]
CLASS="artisynth.demos.tutorial.ToyMuscleFem"
def point(p):
    return [float(p.x),float(p.y),float(p.z)]
def snap(fem):
    return [{"id":int(n.getNumber()),"position":point(n.getPosition()),"dynamic":bool(n.isDynamic())} for n in fem.getNodes()]
def max_move(a,b,dynamic=None):
    assert [r["id"] for r in a]==[r["id"] for r in b]
    d=[math.sqrt(sum((x-y)**2 for x,y in zip(r["position"],s["position"]))) for r,s in zip(a,b) if dynamic is None or r["dynamic"]==dynamic]
    return max(d or [0.0])
def run(excitation):
    loadModel(CLASS)
    fem=find("models/mech/models/fem")
    assert fem is not None, "Upstream tutorial FEM path absent"
    bundles=list(fem.getMuscleBundles())
    assert len(bundles)==12
    before=snap(fem)
    topology=[{"id":int(e.getNumber()),"nodes":[int(n.getNumber()) for n in e.getNodes()]} for e in fem.getElements()]
    assert len(before)>100 and len(topology)>50
    assert all(len(e["nodes"])==8 for e in topology)
    for i,b in enumerate(bundles):
        b.setExcitation(excitation if i%3==2 else 0.0)
    frames=[{"time":float(getTime()),"nodes":before}]
    for k in range(5):
        play(0.02)
        waitForStop()
        t=float(getTime())
        assert abs(t-(k+1)*0.02)<1e-6, ("simulation did not advance",t,k)
        nodes=snap(fem)
        assert all(not math.isnan(x) and not math.isinf(x) for r in nodes for x in r["position"])
        frames.append({"time":t,"nodes":nodes})
    final=frames[-1]["nodes"]
    fixed=max_move(before,final,False)
    assert fixed<1e-8, ("fixed anchor moved",fixed)
    return {"excitation":excitation,"node_count":len(before),"element_count":len(topology),"bundle_count":len(bundles),"bundle_excitation":[float(b.getExcitation()) for b in bundles],"topology":topology,"frames":frames,"max_displacement":max_move(before,final),"max_fixed_displacement":fixed}
try:
    passive=run(0.0)
    active=run(0.15)
    repeat=run(0.15)
    assert passive["topology"]==active["topology"]==repeat["topology"]
    assert passive["frames"][0]["nodes"]==active["frames"][0]["nodes"]==repeat["frames"][0]["nodes"]
    difference=max_move(passive["frames"][-1]["nodes"],active["frames"][-1]["nodes"])
    replay=max_move(active["frames"][-1]["nodes"],repeat["frames"][-1]["nodes"])
    assert difference>1e-5, ("no independent excitation response",difference)
    assert replay<1e-6, ("repeat deviation",replay)
    report={"schema":"oneirifact.rdte.artisynth-core-muscle/v1","scope":"UPSTREAM_SYNTHETIC_TUTORIAL_ONLY","model":CLASS,"cases":[passive,active,repeat],"activation_delta":difference,"repeat_delta":replay,"limits":["No human anatomy or clinical material calibration.","Nodal positions and connectivity only; element Jacobians, stress, volume conservation and contact unqualified.","Dependency libraries downloaded by upstream tooling; captured fingerprints do not imply hermetic dependency lock."]}
    with open(os.path.join(OUT,"receipt.json"),"w") as f:json.dump(report,f,indent=2)
    print("ARTISYNTH_ACTUAL_FEM_WITNESS "+json.dumps({"nodes":active["node_count"],"elements":active["element_count"],"bundles":active["bundle_count"],"activation_delta":difference,"repeat_delta":replay,"fixed_delta":active["max_fixed_displacement"]}))
    quit()
except:
    traceback.print_exc()
    System.exit(2)
