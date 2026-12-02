"""Component-aware fitting experiment; topology islands are not bones."""
import sys,json,math,hashlib,importlib.util
from pathlib import Path
spec=importlib.util.spec_from_file_location("museum_static_fit",Path(__file__).resolve().parents[1]/"maf-static-inverse"/"reconstruct.py")
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
read_bundle,parse_glb,mesh_arrays,fit_parts,reconstruction,heldout_score,overlay_svg=(getattr(module,k) for k in ("read_bundle","parse_glb","mesh_arrays","fit_parts","reconstruction","heldout_score","overlay_svg"))
def run(src,digest,out):
    receipt,_,blob=read_bundle(Path(src),digest)
    doc,buf=parse_glb(blob)
    v,f=mesh_arrays(doc,buf)
    parent=list(range(len(v)))
    def root(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]];i=parent[i]
        return i
    for i in range(0,len(f),3):
        a,b,c=map(root,f[i:i+3]);parent[b]=a;parent[c]=a
    groups={}
    for i,p in enumerate(v):
        if i%13: groups.setdefault(root(i),[]).append(p)
    held=[p for i,p in enumerate(v) if i%13==0]
    train=[p for i,p in enumerate(v) if i%13]
    base=fit_parts(train)
    groups=sorted(groups.values(),key=len,reverse=True)
    fits=[fit_parts(g,1)[0] for g in groups[:128] if len(g)>=20]
    if not fits: raise ValueError("no supported islands")
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    result={"source_sha256":digest,"logical_id":receipt["logical_id"],"baseline":heldout_score(held,base),"component_fit":heldout_score(held,fits),"parts":len(fits),"training_coverage":sum(len(g) for g in groups[:128] if len(g)>=20)/len(train),"native":"NOT_RUN","anatomy":"NOT_RUN","metric_warning":"one-way approximate shell distance; unequal part budgets; no fidelity admission"}
    (out/"recipe.json").write_text(json.dumps(fits))
    (out/"proxy.glb").write_bytes(reconstruction(fits))
    (out/"overlay.svg").write_text(overlay_svg(v,fits))
    (out/"receipt.json").write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
if __name__=="__main__":run(*sys.argv[1:])
