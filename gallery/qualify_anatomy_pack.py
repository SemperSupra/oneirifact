"""Re-verify the exact, independently browser-tested R229 display asset pack.

Custody history: the qualified corpus originally arrived as Actions artifact
15252399892 (zip sha256 f617bbdd...), was repackaged deterministically, and
published once as release anatomy-display-r229-v1. That artifact has expired
(404, verified 2026-12-15) and was never in pinned-artifact custody. The
release asset is the surviving byte-exact custody copy: it contains the same
47 corpus files (per-file digests in pack-manifest.json) and restoring it
repacks byte-identically to the published pack. This qualifier therefore
pins the released pack digest, restores the corpus, and proves the repack is
byte-identical. It does not regenerate assets or mint a new identity; if the
release asset is ever deleted this fails closed instead of silently
re-deriving a different pack. No original raw donor or private source data
is packaged.
"""
import argparse,json
from pathlib import Path
import anatomy_pack as p
PACK_SHA="d71b9df7a88c3811e343de3d34313af718d429da0664f1f516b846d07f0c1c9c"
RELEASE_TAG="anatomy-display-r229-v1"
# Historical provenance of the published pack (expired source artifact).
SOURCE_ARTIFACT_ID=15252399892
SOURCE_SHA256="f617bbdd25b5d8b4ce94ab95046da7403b82f3d16855d0af2f9d2cc732bffb41"
def qualify(source,work):
    p.require(p.digest(source)==PACK_SHA,"unexpected released R229 pack")
    entries=p.verify(source,PACK_SHA)
    p.require(len(entries)==47,"unexpected corpus inventory")
    p.require(sum(r["bytes"] for r in entries.values())==49541257,"unexpected corpus byte count")
    work.mkdir(parents=True,exist_ok=False)
    dest=work/"source"
    p.require(p.restore(source,PACK_SHA,dest)==entries,"restored corpus differs")
    catalog=p.parse((dest/"catalog.json").read_bytes())
    models=[m for d in catalog["datasets"] for m in d["layers"]]
    p.require(len(catalog["datasets"])==4 and len(models)==32,"unexpected model count")
    a=work/"anatomy-display-r229-v1.zip";b=work/"repeat.zip"
    expected=p.pack(dest,a)
    p.require(expected==PACK_SHA and a.read_bytes()==source.read_bytes(),"repack is not byte-identical to released pack")
    p.require(p.pack(dest,b)==expected and a.read_bytes()==b.read_bytes(),"pack nondeterminism")
    b.unlink()
    report={"schema":"oneirifact.browser-display-qualification/v1","source_release_tag":RELEASE_TAG,"source_pack_sha256":PACK_SHA,"source_artifact_id":SOURCE_ARTIFACT_ID,"source_sha256":SOURCE_SHA256,"pack_sha256":expected,"assets":len(entries),"models":len(models),"datasets":len(catalog["datasets"]),"bytes":sum(r["bytes"] for r in entries.values()),"qualified_release_pr":52,"qualified_head":"689060c27417619d803e176d73722d5878289e04","status":"PASS_RELEASED_PACK_ROUNDTRIP"}
    (work/"receipt.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,sort_keys=True))
    print("PACK_SHA256",expected)
    return report
if __name__=="__main__":
    q=argparse.ArgumentParser();q.add_argument("source",type=Path);q.add_argument("work",type=Path);a=q.parse_args()
    qualify(a.source,a.work)
