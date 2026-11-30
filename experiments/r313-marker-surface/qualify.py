"""Replay the released baseline, then reproduce the exact held arm-offset artifact.
No TRC inputs, participant fitting, or anatomical acceptance."""
import json,sys,pathlib,hashlib
import numpy as np
from scipy.spatial.transform import Rotation
from surface import attach,sample,events,selftest,require
donor,inputs,out,scratch=map(pathlib.Path,sys.argv[1:]);out.mkdir();scratch.mkdir()
sys.path.insert(0,str(donor/'experiments/r283-upper-limb'))
from audit import Model
sha=lambda b:hashlib.sha256(b).hexdigest()
pins={'male-squat':('00d167fb3403d3e346088523082269eadd0b6286772f2687759d48cde1a8b430','f529d79f5e26d4b07ded62883e7c8e170f06ed2d5e5d90d0c01a20581c6e89f0'),'female-squat':('fdb5b25c56d9f9d332194bfa8954ac7c3b27dcc2433878c2100b406430af94f5','8b353c986e7c139b42b7aa174f224184b4158d9b6346cc9a8f3097c1bc62f283')}
def write(p,x):
    p.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+'\n')
def patch(m):
    # Reproduce the prior R305 diagnostic candidate, not an accepted correction.
    b=bytearray(m.raw);ranges=[];uses={}
    for a in m.g['animations']:
        for c in a['channels']:
            i=a['samplers'][c['sampler']]['output'];uses[i]=uses.get(i,0)+1
    a=m.clips['squatting']
    for side in ('L','R'):
        j=m.n['upperarm01.'+side];c=next(c for c in a['channels'] if c['target']=={'node':m.js[j],'path':'rotation'})
        i=a['samplers'][c['sampler']]['output'];_,dt,k,off,stride=m.layout(i)
        require(uses[i]==1 and dt==np.dtype('<f4') and k==4 and stride==16,'unsafe rotation accessor')
        axis=m.bind[m.parents[j],:3,:3].T@np.array([1.,0.,0.]);axis/=np.linalg.norm(axis)
        q=(Rotation.from_rotvec(axis*np.radians(-75))*Rotation.from_quat(m.acc(i))).as_quat().astype('<f4').tobytes()
        lo=m.offset+off;hi=lo+len(q);require(all(hi<=x or lo>=y for x,y in ranges),'overlapping edits')
        b[lo:hi]=q;ranges.append((lo,hi))
    at=0
    for lo,hi in sorted(ranges):
        require(b[at:lo]==m.raw[at:lo],'unrelated bytes changed');at=hi
    require(b[at:]==m.raw[at:],'unrelated tail changed')
    return bytes(b)
def tracks(m,mp):
    points=np.stack([m.pose('squatting',float(i)/96)[0] for i in range(97)])
    require(np.isfinite(points).all(),'nonfinite pose')
    markers=np.stack([sample(p,mp) for p in points]);names=list(mp)
    mean=lambda n:markers[:,[names.index(x) for x in n]].mean(1)
    height=(mean(['LASI','RASI','LPSI','RPSI'])-mean(['LHEE','RHEE','LTOE','RTOE']))[:,1]
    return points,markers,events(height)
selftest();rows=[]
for d in json.loads((inputs/'models.json').read_text())['reports']:
    name=d['id'];base,candidate=pins[name];raw=(inputs/d['glb']).read_bytes();require(sha(raw)==base,'baseline pin')
    m=Model(raw);mp=attach(m);require(len({v['triangle'] for v in mp.values()})==20,'duplicate marker triangles')
    p,b,e=tracks(m,mp);ref=np.fromfile(inputs/(name+'.vertices.f32'),dtype='<f4').reshape(49,len(m.p),3)
    err=float(np.max(np.abs(p[::2]-ref)));require(err<2e-5,'independent baseline replay discrepancy')
    write(out/(name+'-frozen-map.json'),{'source_sha256':base,'attachment_semantics':'barycentric of posed source triangle; uncalibrated skin proxy','markers':mp,'phase':e,'limits':'not participant placement; dataset protocol/footwear unknown'})
    frozen=sha((out/(name+'-frozen-map.json')).read_bytes())
    raw2=patch(m);require(sha(raw2)==candidate,'prior candidate replay digest')
    c=Model(raw2);require(all(np.array_equal(getattr(m,x),getattr(c,x)) for x in ('p','tri','j','w','ib')),'geometry or skin drift')
    p2,t,e2=tracks(c,mp);require(e==e2,'candidate phase drift');require(sha((out/(name+'-frozen-map.json')).read_bytes())==frozen,'map drift')
    (scratch/(name+'.glb')).write_bytes(raw2);p2.astype('<f4').tofile(scratch/(name+'.f32'))
    np.savez_compressed(out/(name+'-tracks.npz'),names=list(mp),baseline_xyz_m=b,candidate_xyz_m=t,time_s=np.arange(97)/24)
    rows.append({'id':name,'baseline_sha256':base,'candidate_sha256':candidate,'frozen_map_sha256':frozen,'baseline_independent_max_abs_m':err,'events':e,'max_target_distance_m':max(v['target_distance_m'] for v in mp.values()),'status':'DIAGNOSTIC_ONLY_HELD'})
require(len(rows)==2 and rows[0]['events']==rows[1]['events'],'shared phase failed')
write(out/'receipt.json',{'status':'PROXY_REPLAY_ONLY','held_reference_accessed':False,'models':rows,'limits':'No physical marker calibration or candidate promotion; independent candidate replay is a separate required workflow step.'})
