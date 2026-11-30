import sys,json,pathlib,hashlib
import numpy as np
from PIL import Image,ImageDraw
from scipy.spatial.transform import Rotation
donor,inputs,out=map(pathlib.Path,sys.argv[1:4]);out.mkdir()
sys.path.insert(0,str(donor/'experiments/r283-upper-limb'))
from audit import Model
def chain(m,j):
    result=[]
    while True:
        assert j not in result
        result.append(j)
        if j not in m.parents:return result
        j=m.parents[j]
def role(n):
    n=n.lower()
    return 'scapula' if 'scapul' in n else 'clavicle' if ('clav' in n or 'collar' in n) else 'unknown'
assert role('upperarm01.L')=='unknown' and role('collar.L')=='clavicle'
rows=[]
for d in json.loads((inputs/'models.json').read_text())['reports']:
    raw=(inputs/d['glb']).read_bytes();m=Model(raw);assert m.hash==d['glb_sha256']
    a=m.clips[d['clip']]
    tracks={c['target']['node']:a['samplers'][c['sampler']] for c in a['channels'] if c['target']['path']=='rotation'}
    p,w=m.pose(d['clip'],.5);assert np.isfinite(p).all()
    sides={}
    for s in ('L','R'):
        ids=chain(m,m.n['upperarm01.'+s]);rr=[]
        for j in ids:
            t=tracks.get(m.js[j]);q=m.acc(t['output']) if t else None
            rr.append(dict(name=m.names[j],role=role(m.names[j]),rotation_keys=len(q) if q is not None else 0,rotation_excursion_deg=float(np.degrees((Rotation.from_quat(q[0]).inv()*Rotation.from_quat(q)).magnitude().max())) if q is not None else None,skin_vertices=int((m.reg(lambda n:n==m.names[j])>0.01).sum()),world_position=w[j,:3,3].tolist()))
        roles={x['role'] for x in rr if x['rotation_keys']>1 and x['skin_vertices']>0}
        sides[s]={'chain':rr,'verdict':'NAMED_TRACKS_PRESENT_UNCALIBRATED' if {'scapula','clavicle'}<=roles else 'ABSTAIN_MISSING_EXPLICIT_COUPLED_TRACKS'}
    im=Image.new('RGB',(800,600),'#f0f3f5');draw=ImageDraw.Draw(im)
    q=p[:,[0,1]];center=(q.max(0)+q.min(0))/2;scale=490/max(np.ptp(q,axis=0));xy=(q-center)*[scale,-scale]+[400,310]
    for i in np.argsort(p[m.tri,2].mean(1)):
        draw.polygon([tuple(v) for v in xy[m.tri[i]]],fill='#aebbc4')
    for s in ('L','R'):
        ids=chain(m,m.n['upperarm01.'+s]);pts=(w[ids,:3,3][:,[0,1]]-center)*[scale,-scale]+[400,310]
        draw.line([tuple(v) for v in pts],fill='#bf4e30',width=3)
        for k,pt in enumerate(pts[:3]):
            x,y=pt;draw.ellipse((x-3,y-3,x+3,y+3),fill='#bf4e30')
            draw.text((x+(8 if s=='L' else -110),y-12),m.names[ids[k]],fill='#20252a')
    draw.text((10,10),d['id']+' | actual posed source mesh, phase 0.5 | joint ancestry only',fill='#20252a')
    dest=out/(d['id']+'.png');im.save(dest)
    rows.append(dict(id=d['id'],sha256=m.hash,vertices=len(p),sides=sides,image_sha256=hashlib.sha256(dest.read_bytes()).hexdigest()))
assert len(rows)==2
(out/'receipt.json').write_text(json.dumps({'status':'EXECUTED_RIG_INVENTORY','models':rows,'limits':'Named tracks are not evidence of anatomical equivalence or physiological motion. No candidate promotion.'},indent=2))
