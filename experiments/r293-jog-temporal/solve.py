"""R293 H1: source-locked periodic arm adjustment; sampled diagnostic only.
Prior R291 holdout is now training evidence. New odd 1/64 phases are held.
"""
import argparse, json, os, pathlib, sys, itertools
import numpy as np
from scipy.spatial.transform import Rotation
from PIL import Image
root=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'r291-residual-hand'))
from solve import Geometry, patch, compare, totals, decide
from triangle_holdout import FIXTURES, selftest, panel
from audit import Model, SIDES, sha, unit

KEY='female-late_adulthood'
CLIP='jogging'
R291_SHA='c72e1f28bc7c11a729fbd55fab2811175b10cee23d9c7ec7d533c37a21e49489'
TRAIN=tuple(i/32 for i in range(33))
HELD=tuple(i/64 for i in range(1,64,2))
# Finite parameter sweep. Max total offset relative to R283 is 8/9 degrees.
# The profile is determined from known R291 failures, not the new holdout.
GRID=[(0,0,1)]
GRID+=sorted([(a,b,k) for a,b,k in itertools.product((0,2,4,6),(0,3,6),(1,2)) if a or b],key=lambda x:(x[0]**2+x[1]**2,x[2],x[0],x[1]))

def profile(ph,side,k):
    shift=0 if side=='L' else .25
    return ((1+np.cos(4*np.pi*(np.asarray(ph)-shift)))*.5)**k

def profile_controls():
    for k in (1,2):
        t=np.linspace(0,1,1001);l=profile(t,'L',k);r=profile(t,'R',k)
        assert np.all((l>=0)&(l<=1)) and np.all((r>=0)&(r<=1))
        assert np.allclose(l[0],l[-1]) and np.allclose(r[0],r[-1])
        assert np.allclose(profile(t+.25,'R',k),l)
        assert profile([0,.5],'L',k).min()>.999
        assert profile([.25,.75],'L',k).max()<1e-12
    assert not set(TRAIN)&set(HELD)
    return dict(periodic='PASS',bounded='PASS',side_phase_shift='PASS',disjoint_holdout='PASS')

def derive(m,a,b,k):
    assert (a,b,k) in GRID
    data=bytearray(m.raw);ranges=[];rates=[];uses={}
    for anim in m.g['animations']:
        for c in anim['channels']:
            i=anim['samplers'][c['sampler']]['output'];uses[i]=uses.get(i,0)+1
    anim=m.clips[CLIP]
    duration=max(float(m.acc(x['input']).ravel()[-1]) for x in anim['samplers'])
    assert duration>0
    for s in SIDES:
        for name,peak in [('upperarm01',a),('lowerarm01',b)]:
            if not peak:continue
            j=m.n[name+'.'+s];node=m.js[j]
            c=next(x for x in anim['channels'] if x['target']=={'node':node,'path':'rotation'})
            sampler=anim['samplers'][c['sampler']]
            i=sampler['output'];ts=m.acc(sampler['input']).ravel()
            ac,dt,w,off,stride=m.layout(i)
            assert uses[i]==1 and dt==np.dtype('<f4') and w==4 and stride==16
            assert len(ts)==ac['count'] and np.all(np.diff(ts)>0)
            axis=unit(m.bind[m.parents[j],:3,:3].T@np.array([0.,0.,1.]))
            degrees=peak*profile(ts/duration,s,k)
            rotvec=np.radians(degrees)[:,None]*axis[None,:]*(1 if s=='L' else -1)
            old=m.acc(i).astype(float)
            q=(Rotation.from_rotvec(rotvec)*Rotation.from_quat(old)).as_quat()
            # Quaternion hemisphere alignment on the actual key sequence.
            for row in range(1,len(q)):
                if q[row]@q[row-1]<0:q[row]*=-1
            assert np.max(np.abs(np.linalg.norm(q,axis=1)-1))<1e-6
            start=m.offset+off;end=start+len(q)*16
            assert all(end<=x or start>=y for x,y in ranges)
            data[start:end]=q.astype('<f4').tobytes();ranges.append((start,end))
            # Added correction speed, not an anatomical ROM threshold.
            rates.append(dict(joint=name+'.'+s,peak_deg=float(degrees.max()),max_added_rate_deg_s=float(np.max(np.abs(np.diff(degrees)/np.diff(ts)))) if len(ts)>1 else 0.))
    at=0
    for x,y in sorted(ranges):
        assert x>=at and data[at:x]==m.raw[at:x];at=y
    assert data[at:]==m.raw[at:]
    return bytes(data),ranges,rates

def evaluate(g,current,original,trial,phases,pre=None,ray=False):
    if pre is None:pre=[(g.state(current,CLIP,f,ray)[0],g.state(original,CLIP,f,ray)[0]) for f in phases]
    rows=[]
    for f,(b,o) in zip(phases,pre):
        t=g.state(trial,CLIP,f,ray)[0]
        r=compare(b,t,f)
        # Prevent accumulating deformation regressions against pre-R291
        # source as well as the immediate baseline.
        r['cumulative_guards']=compare(o,t,f)['guard_failures']
        r['new_ray_sides']=[s for s in SIDES if b[s].get('paired_ray_max_mm',0)<=1<t[s].get('paired_ray_max_mm',0)] if ray else []
        rows.append(r)
    d=decide(rows);d['cumulative_guards']=sum(len(x['cumulative_guards']) for x in rows)
    d['new_ray_sides']=sum(len(x['new_ray_sides']) for x in rows)
    return d,rows

def main():
    p=argparse.ArgumentParser();p.add_argument('inputs',type=pathlib.Path);p.add_argument('out',type=pathlib.Path);args=p.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    negatives={**selftest(),**profile_controls()}
    path=args.inputs/(KEY+'-adult-reference-organs.glb')
    src=Model(path.read_bytes());expected,frozen_sha,offsets=FIXTURES[KEY]
    assert src.hash==expected
    original=Model(src.derive(offsets)[0]);assert original.hash==frozen_sha
    # Recreate exact R291 asset, not a newly chosen substitute.
    walking=Model(patch(original,'walking',2,3)[0])
    current=Model(patch(walking,'jogging',2,3)[0]);assert current.hash==R291_SHA
    g=Geometry(original)
    trainpre=[(g.state(current,CLIP,f)[0],g.state(original,CLIP,f)[0]) for f in TRAIN]
    assert sum(x[0][s]['transverse_pairs'] for x in trainpre for s in SIDES)>0,'Expected R291 RED absent'
    candidates=[];best=None
    for a,b,k in GRID:
        data,ranges,rates=derive(current,a,b,k);m=Model(data)
        d,_=evaluate(g,current,original,m,TRAIN,trainpre)
        row=dict(upper_peak=a,forearm_peak=b,profile_power=k,**d)
        candidates.append(row)
        print('R293_TRAIN',a,b,k,d['candidate']['crossing_sides'],d['candidate']['triangle_pairs'],'guard',d['guards'],d['cumulative_guards'],flush=True)
        if d['guards'] or d['cumulative_guards'] or d['new_crossing_sides']:continue
        score=(d['candidate']['crossing_sides'],d['candidate']['triangle_pairs'],a*a+b*b,k,a,b)
        if best is None or score<best[0]:best=(score,a,b,k)
        if score[0]==score[1]==0:break
    # If cumulative baseline already violates a guard, report the bounded search
    # as unresolved rather than relax constraints. Preserve exact prior asset.
    selected=best is not None
    _,a,b,k=best if selected else (None,0,0,1)
    data,ranges,rates=derive(current,a,b,k);m=Model(data)
    assert np.array_equal(m.tri,current.tri) and np.array_equal(m.p,current.p)
    train,tr=evaluate(g,current,original,m,TRAIN,ray=True)
    # Holdout is accessed for the first time only AFTER selection is frozen.
    held,hr=evaluate(g,current,original,m,HELD,ray=True)
    def accepted(d):
        return d['candidate']['crossing_sides']==0 and d['candidate']['ray_positive_sides']==0 and d['guards']==0 and d['cumulative_guards']==0 and d['new_crossing_sides']==0 and d['new_ray_sides']==0
    verdict='NO_DETECTED_CROSSING_SAMPLED_ONLY_UNKNOWN_CONTAINMENT' if selected and accepted(train) and accepted(held) else 'RESIDUAL_OR_GUARD_RED'
    # Visualize both worst remaining frame and strongest improvement.
    witnesses=[
        ('worst',max((x['candidate'][s]['transverse_pairs'],x['base'][s]['transverse_pairs'],x['phase'],s) for x in hr for s in SIDES)),
        ('improvement',max((x['base'][s]['transverse_pairs']-x['candidate'][s]['transverse_pairs'],x['base'][s]['transverse_pairs'],x['phase'],s) for x in hr for s in SIDES))
    ];images=[]
    for label,(_,__,f,s) in witnesses:
        br,p,w=g.state(current,CLIP,f);ar,q,z=g.state(m,CLIP,f)
        im=Image.new('RGB',(1080,580))
        im.paste(panel(current,p,w,br,CLIP,f,s,'Frozen R291'),(0,0))
        im.paste(panel(m,q,z,ar,CLIP,f,s,'Periodic R293'),(540,0))
        png=args.out/('r293-jog-'+label+'.png');im.save(png)
        images.append(dict(name=png.name,sha256=sha(png.read_bytes()),phase=f,side=s))
    glb=args.out/'female-late_adulthood-r293-experimental.glb';glb.write_bytes(m.raw)
    assert src.raw==path.read_bytes()
    report=dict(schema='oneirifact.r293.temporal-jog/v1',source_commit=os.getenv('GITHUB_SHA','LOCAL'),source_sha256=src.hash,r283_sha256=original.hash,r291_sha256=current.hash,candidate_sha256=m.hash,glb=glb.name,clip=CLIP,negative_controls=negatives,train_phases=TRAIN,held_phases=HELD,selection_satisfied_guards=selected,selected=dict(upper_peak=a,forearm_peak=b,profile_power=k),modified_ranges=ranges,added_rotation_rates=rates,attempts=candidates,train=train,held=held,train_rows=tr,held_rows=hr,images=images,core_topology=g.critic.topology,verdict=verdict,limits=['One late-adulthood model and one native jog clip; no participant/morphology generalization.','Source R291 previously observed samples used for fitting; only odd 1/64 phases are new.','Comparative numerical guards are not clinical limits.','Open core and unknown ray coverage prohibit continuous collision or containment PASS.','No source product change; actual GLB is experimental only.'])
    (args.out/'receipt.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print('R293_RESULT',report['selected'],train,held,verdict,flush=True)
if __name__=='__main__':main()
