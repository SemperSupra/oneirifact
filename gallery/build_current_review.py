"""Materialize only the four locked current-review GLBs from admitted source.
No external artifact URL or expired Actions archive is required at deployment.
All corrections and anatomical references remain experimental.
"""
import argparse, hashlib, importlib.util, json, math, os, pathlib
import numpy as np
from PIL import Image, ImageDraw
from scipy.spatial.transform import Rotation

ROOT=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('r294_containment',ROOT/'experiments/r294-core-containment/containment.py')
r294=importlib.util.module_from_spec(spec);spec.loader.exec_module(r294)
from triangle_holdout import FIXTURES
from solve import patch
from audit import Model, sha

EXPECTED_IDS=('female75','female25','male25','male75')
COMPARE_SHA='c158d3a3fa4dcbb895813606448ac2d11f7773ab7a7a4594c905587078bd5717'

def preview(model,entry):
    p,_=model.pose(entry['default_clip'],entry['preview_phase'])
    # Actual full posed exterior mesh, not generated concept imagery.
    q=p@Rotation.from_euler('y',18,degrees=True).as_matrix().T
    lo=q.min(0);hi=q.max(0);center=(lo+hi)/2
    scale=min(400/max(hi[0]-lo[0],1e-6),475/max(hi[1]-lo[1],1e-6))
    xy=np.column_stack([240+(q[:,0]-center[0])*scale,270-(q[:,1]-center[1])*scale])
    tris=model.tri;pts=q[tris];normal=np.cross(pts[:,1]-pts[:,0],pts[:,2]-pts[:,0])
    normal=normal/np.maximum(np.linalg.norm(normal,axis=1,keepdims=True),1e-12)
    light=np.clip(.60+.40*(normal@np.array([-.35,.5,.78])),.25,1.)
    colors=(light[:,None]*np.array([175,196,208])[None,:]).astype(int)
    im=Image.new('RGB',(480,540),'#111b25');draw=ImageDraw.Draw(im)
    for i in np.argsort(pts[:,:,2].mean(1)):
        draw.polygon([tuple(v) for v in xy[tris[i]]],fill=tuple(colors[i]))
    return im

def materialize(site,inputs):
    catalog_file=site/'review/catalog.json';catalog=json.loads(catalog_file.read_text())
    assert catalog['schema']=='oneirifact.current-human-review/v1'
    assert catalog['status']=='EXPERIMENTAL_NOT_PRODUCT_ACCEPTED'
    assert tuple(e['id'] for e in catalog['entries'])==EXPECTED_IDS
    out=site/'review/data';out.mkdir(parents=True,exist_ok=False)
    records=[];prior=None;latest=None
    for e in catalog['entries']:
        key=e['sex']+'-'+e['stage'];path=inputs/e['sex']/(key+'-adult-reference-organs.glb')
        original=Model(path.read_bytes());source_sha,frozen_sha,offsets=FIXTURES[key]
        assert original.hash==source_sha,('Original GLB mismatch',key,original.hash)
        frozen=Model(original.derive(offsets)[0]);assert frozen.hash==frozen_sha
        candidate=frozen
        if e['id']=='female25':
            candidate=Model(patch(frozen,'squatting',2,0)[0])
        elif e['id']=='female75':
            prior=Model(patch(Model(patch(frozen,'walking',2,3)[0]),'jogging',2,3)[0])
            assert prior.hash==r294.r293.R291_SHA
            candidate=Model(r294.r293.derive(prior,2,3,1)[0]);latest=candidate
        assert candidate.hash==e['sha256'] and len(candidate.raw)==e['bytes'],('Current GLB mismatch',key,candidate.hash)
        assert np.array_equal(candidate.p,original.p) and np.array_equal(candidate.tri,original.tri)
        assert set(e['clips'])<=set(candidate.clips)
        assert original.raw==path.read_bytes()
        glb=out/(e['id']+'.glb');glb.write_bytes(candidate.raw)
        png=out/(e['id']+'.png');preview(candidate,e).save(png)
        records.append(dict(id=e['id'],source_sha256=source_sha,glb=glb.name,glb_sha256=candidate.hash,bytes=len(candidate.raw),preview=png.name,preview_sha256=sha(png.read_bytes()),phase=e['preview_phase'],clip=e['default_clip'],exterior_triangles=len(candidate.tri)))
        print('R295_CURRENT_MODEL',e['id'],candidate.hash,flush=True)
    assert prior is not None and latest is not None
    oracle=r294.Containment(prior);phase=.984375;side='L'
    a=oracle.inspect(prior,phase)[0];b=oracle.inspect(latest,phase)[0]
    assert a[side]['inside']>0 and b[side]['inside']==b[side]['unknown']==b[side]['surface_crossing_pairs']==0
    im=Image.new('RGB',(1080,885))
    im.paste(r294.viz(oracle,prior,phase,side,'Frozen R291'),(0,0))
    im.paste(r294.viz(oracle,latest,phase,side,'Frozen R293'),(540,0))
    image=out/'r294-containment.png';im.save(image)
    # The full R294 32-phase result is linked to the actual independently
    # qualified run. Here the original witness is regenerated from the GLBs.
    assert sha(image.read_bytes())==COMPARE_SHA,'R294 original visual witness parity failed'
    report=dict(schema='oneirifact.current-review-materialization/v1',source_commit=os.getenv('GITHUB_SHA','LOCAL'),status='EXACT_MODELS_REPRODUCED_RESEARCH_ONLY',catalog_sha256=sha(catalog_file.read_bytes()),models=records,comparison=dict(name=image.name,sha256=COMPARE_SHA,phase=phase,side=side,prior_inside=a[side]['inside'],candidate_inside=b[side]['inside'],candidate_unknown=b[side]['unknown']),limits=['No old model substituted on failure.','Four original public-source adult research candidates only.','Adult donor organs not age-specific.','Continuous clearance, physical motion and anatomical acceptance remain held.'])
    (out/'build-receipt.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print('R295_CURRENT_REVIEW_MATERIALIZED',len(records),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('site',type=pathlib.Path);p.add_argument('inputs',type=pathlib.Path);a=p.parse_args()
    materialize(a.site,a.inputs)
