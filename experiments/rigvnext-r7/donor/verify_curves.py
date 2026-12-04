import zipfile,io,json,hashlib,sys
from pathlib import Path
import numpy as np
z=zipfile.ZipFile(sys.argv[1]);out=Path(sys.argv[2]);r=json.loads((out/"receipt.json").read_text())
assert len(r["donors"])==2 and z.testzip() is None
for d in r["donors"]:
    n=d["donor"];p=out/n;m=np.load(io.BytesIO(z.read("evidence/"+n+"/mesh.npz")));prev=np.load(io.BytesIO(z.read("evidence/"+n+"/actual.npz")));a=np.load(p/"actual.npz")
    ref=m["go_reference"]
    assert np.max(np.linalg.norm(a["prior_replay"]-prev["dense_LBS"],axis=2))<2e-5
    for key,label in [("prior_replay","original"),("explicit_linear","linear"),("direct","direct")]:
        e=np.max(np.linalg.norm(a[key]-ref,axis=2),axis=1);assert len(e)==9 and np.max(np.abs(e-[x["max_error_m"] for x in d[label]]))<1e-10
    assert max(x["max_error_m"] for x in d["direct"])<2e-5
    assert d["linear_pass"]==all(x["max_error_m"]<2e-5 for x in d["linear"])
    c=json.loads((p/"curves.json").read_text())
    for x,y in zip(c["before"],c["after"]):
        assert [(k["frame"],k["value"]) for k in x["keys"]]==[(k["frame"],k["value"]) for k in y["keys"]] and all(k["interpolation"]=="LINEAR" for k in y["keys"])
print("INDEPENDENT saved-scene original/linear/direct sampled readback PASS")
