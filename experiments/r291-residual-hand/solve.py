"""R291 bounded residual hand-contact pose experiment; source-first, not clinical.
Select once on known R288 phases; never tune on the new odd 1/32 holdout.
"""
import argparse, json, math, os, pathlib, sys, itertools
import numpy as np
from scipy.spatial.transform import Rotation
from PIL import Image
here=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(here/'r288-hand-contact'))
from triangle_holdout import Critic, FIXTURES, PHASES, CLIPS, panel, selftest
from audit import Model, SIDES, sha, unit, angle, crossings

TARGETS={'female-early_adulthood':('squatting',),'female-late_adulthood':('walking','jogging')}
HOLD=tuple(i/32 for i in range(1,32,2))
RECHECK=(0.,.25,.5,.75,1.)
GRID=tuple(sorted(itertools.product((0,2,4,6,8),(0,3,6,9,12)),key=lambda a:(a[0]**2+a[1]**2,a[0],a[1])))
GUARDS={'wrist_axis_delta_deg_max':5.,'elbow_axis_delta_deg_max':12.01,'local_edge_p05_drop_max':.05,'local_edge_p95_increase_max':.05}
def patch(m,clip,upper,lower):
    assert clip in CLIPS and (upper,lower) in GRID
    data=bytearray(m.raw);ranges=[];uses={}
    for a in m.g['animations']:
        for c in a['channels']:
            i=a['samplers'][c['sampler']]['output'];uses[i]=uses.get(i,0)+1
    a=m.clips[clip]
    for side in SIDES:
        for name,degree in [('upperarm01',upper),('lowerarm01',lower)]:
            if not degree:continue
            joint=m.n[name+'.'+side];node=m.js[joint]
            c=next(c for c in a['channels'] if c['target']=={'node':node,'path':'rotation'})
            i=a['samplers'][c['sampler']]['output'];layout,dt,k,off,stride=m.layout(i)
            assert uses[i]==1 and dt==np.dtype('<f4') and k==4 and stride==16
            axis=unit(m.bind[m.parents[joint],:3,:3].T@np.array([0.,0.,1.]))
            delta=Rotation.from_rotvec(axis*math.radians(degree if side=='L' else -degree))
            new=(delta*Rotation.from_quat(m.acc(i))).as_quat().astype('<f4').tobytes()
            start=m.offset+off;end=start+len(new)
            assert all(end<=x or start>=y for x,y in ranges)
            data[start:end]=new;ranges.append((start,end))
    at=0
    for x,y in sorted(ranges):
        assert data[at:x]==m.raw[at:x];at=y
    assert data[at:]==m.raw[at:]
    return bytes(data),ranges

class Geometry:
    def __init__(self,m):
        self.m=m;self.critic=Critic(m)
        self.edges=np.unique(np.sort(np.concatenate([m.tri[:,[0,1]],m.tri[:,[1,2]],m.tri[:,[2,0]]]),axis=1),axis=0)
        self.rest_lengths=np.linalg.norm(m.p[self.edges[:,0]]-m.p[self.edges[:,1]],axis=1)
        mid=m.p[self.edges].mean(1)
        height=np.ptp(m.p[:,1]);self.regions={}
        for s in SIDES:
            for name,r in [('wrist',.045),('upperarm01',.08)]:
                center=m.bind[m.n[name+'.'+s],:3,3]
                mask=(np.linalg.norm(mid-center,axis=1)<r*height)&(self.rest_lengths>1e-6)
                assert mask.sum()>30,'Missing local source skin edges'
                self.regions[name+'.'+s]=mask
    def state(self,m,clip,f,ray=False):
        p,w=m.pose(clip,f);r=self.critic.inspect(p)
        lengths=np.linalg.norm(p[self.edges[:,0]]-p[self.edges[:,1]],axis=1)
        for s in SIDES:
            j=lambda n:w[m.n[n+'.'+s],:3,3]
            r[s]['wrist_axis_deg']=angle(j('wrist')-j('lowerarm01'),j('finger3-1')-j('wrist'))
            r[s]['elbow_axis_deg']=angle(j('lowerarm01')-j('upperarm01'),j('wrist')-j('lowerarm01'))
            for n in ('wrist','upperarm01'):
                ix=self.regions[n+'.'+s];v=lengths[ix]/self.rest_lengths[ix]
                r[s][n+'_edge_p05']=float(np.quantile(v,.05))
                r[s][n+'_edge_p95']=float(np.quantile(v,.95))
            if ray:
                v=crossings(p[m.hand[s]],p[m.ct])
                r[s]['paired_ray_max_mm']=float(v[:,0].max())
                r[s]['paired_ray_positive_vertices']=int((v[:,0]>1).sum())
                r[s]['paired_ray_valid']=int(v[:,1].sum())
                r[s]['paired_ray_total']=len(v)
        return r,p,w

def compare(base,trial,phase):
    guards=[]
    for s in SIDES:
        b=base[s];a=trial[s]
        for name,tol in [('wrist_axis_deg',5.),('elbow_axis_deg',12.01)]:
            if abs(a[name]-b[name])>tol+1e-7:guards.append(s+':'+name)
        for n in ('wrist','upperarm01'):
            if a[n+'_edge_p05']<b[n+'_edge_p05']-.05:guards.append(s+':'+n+'_p05')
            if a[n+'_edge_p95']>b[n+'_edge_p95']+.05:guards.append(s+':'+n+'_p95')
    return dict(phase=phase,base=base,candidate=trial,guard_failures=guards)

def totals(rows,field):
    v=[r[field][s] for r in rows for s in SIDES]
    return dict(side_samples=len(v),crossing_sides=sum(x['transverse_pairs']>0 for x in v),triangle_pairs=sum(x['transverse_pairs'] for x in v),thumb_pairs=sum(x['thumb_transverse_pairs'] for x in v),ambiguous_sides=sum(x['ambiguous_touch_pairs']+x['degenerate_pairs']>0 for x in v),ray_positive_sides=sum(x.get('paired_ray_max_mm',0)>1 for x in v),ray_unknown_vertices=sum(x.get('paired_ray_total',0)-x.get('paired_ray_valid',0) for x in v))

def decide(rows):
    b=totals(rows,'base');a=totals(rows,'candidate')
    guards=sum(len(r['guard_failures']) for r in rows)
    new=sum(r['base'][s]['transverse_pairs']==0 and r['candidate'][s]['transverse_pairs']>0 for r in rows for s in SIDES)
    return dict(base=b,candidate=a,guards=guards,new_crossing_sides=new)

def collect(g,base,trial,clip,phases,base_rows=None,ray=False):
    if base_rows is None:base_rows=[g.state(base,clip,f,ray)[0] for f in phases]
    return [compare(b,g.state(trial,clip,f,ray)[0],f) for b,f in zip(base_rows,phases)]

def run_model(path,out):
    key=path.name.removesuffix('-adult-reference-organs.glb')
    orig=Model(path.read_bytes());expected,frozen_sha,offsets=FIXTURES[key];assert orig.hash==expected
    frozen=Model(orig.derive(offsets)[0]);assert frozen.hash==frozen_sha
    g=Geometry(frozen);decisions=[];current=frozen
    assert not (set(PHASES)&set(HOLD)) and not (set(RECHECK)&set(HOLD))
    for clip in TARGETS[key]:
        base_rows=[g.state(frozen,clip,f)[0] for f in PHASES]
        # Fail closed if the actual previous RED is no longer reproducible.
        baseline=sum(r[s]['transverse_pairs'] for r in base_rows for s in SIDES)
        assert baseline>0,(key,clip,baseline)
        attempts=[];best=None
        for upper,lower in GRID:
            data,ranges=patch(frozen,clip,upper,lower);m=Model(data)
            rows=collect(g,frozen,m,clip,PHASES,base_rows)
            d=decide(rows);attempt=dict(upper_deg=upper,forearm_deg=lower,**d);attempts.append(attempt)
            if d['guards'] or d['new_crossing_sides']:continue
            score=(d['candidate']['crossing_sides'],d['candidate']['triangle_pairs'],upper**2+lower**2,upper,lower)
            if best is None or score<best[0]:best=(score,upper,lower)
            if score[0]==0 and score[1]==0:break
        assert best is not None,'Identity should always satisfy comparative guards'
        _,upper,lower=best
        # No access to held-out poses occurred during selection.
        data,ranges=patch(current,clip,upper,lower);current=Model(data)
        train=collect(g,frozen,current,clip,PHASES,ray=True)
        held=collect(g,frozen,current,clip,HOLD,ray=True)
        recheck=collect(g,frozen,current,clip,RECHECK,ray=True)
        d=decide(held);t=decide(train);r=decide(recheck)
        # Preserve source-native clipping, static geometry, and all untargeted data.
        assert np.array_equal(current.tri,frozen.tri) and np.array_equal(current.p,frozen.p)
        verdict='NO_DETECTED_CROSSING_SAMPLED_ONLY_UNKNOWN_CONTAINMENT' if all(x['candidate']['crossing_sides']==0 and x['candidate']['ray_positive_sides']==0 and x['guards']==0 and x['new_crossing_sides']==0 for x in (t,d,r)) else 'RESIDUAL_OR_NONREGRESSION_RED'
        # Choose worst old/new holdout frame for actual source mesh review.
        _,_,f,s=max((row['candidate'][s]['transverse_pairs'],row['base'][s]['transverse_pairs'],row['phase'],s) for row in held for s in SIDES)
        br,p,w=g.state(frozen,clip,f);ar,q,z=g.state(current,clip,f)
        img=Image.new('RGB',(1080,580))
        img.paste(panel(frozen,p,w,br,clip,f,s,'Frozen R283'),(0,0))
        img.paste(panel(current,q,z,ar,clip,f,s,'Bounded R291'),(540,0))
        png=out/(key+'-'+clip+'-residual.png');img.save(png)
        decisions.append(dict(clip=clip,selected_upper_deg=upper,selected_forearm_deg=lower,training_attempts=attempts,train=t,holdout=d,original_phase_regression=r,train_rows=train,holdout_rows=held,regression_rows=recheck,modified_ranges=ranges,review_png=png.name,review_sha256=sha(png.read_bytes()),verdict=verdict))
        print('R291_RESIDUAL',key,clip,'offsets',upper,lower,'train',t['candidate'],'holdout',d['candidate'],'guards',d['guards'],'verdict',verdict,flush=True)
    # Verify byte-level diff confined to listed non-overlapping rotation accessors.
    intervals=sorted((a,b) for row in decisions for a,b in row['modified_ranges']);at=0
    for a,b in intervals:
        assert a>=at and current.raw[at:a]==frozen.raw[at:a];at=b
    assert current.raw[at:]==frozen.raw[at:]
    assert orig.raw==path.read_bytes()
    result=out/(key+'-r291-experimental.glb');result.write_bytes(current.raw)
    return dict(model=key,source_sha256=orig.hash,frozen_sha256=frozen.hash,candidate_sha256=current.hash,experimental_glb=result.name,decisions=decisions,core_topology=g.critic.topology)

def main():
    a=argparse.ArgumentParser();a.add_argument('inputs',type=pathlib.Path);a.add_argument('out',type=pathlib.Path);a.add_argument('stage',choices=['early_adulthood','late_adulthood']);q=a.parse_args();q.out.mkdir(parents=True,exist_ok=True)
    negatives=selftest()
    p=q.inputs/('female-'+q.stage+'-adult-reference-organs.glb')
    result=run_model(p,q.out)
    report=dict(schema='oneirifact.r291.residual-hand/v1',source_commit=os.getenv('GITHUB_SHA','LOCAL'),status='EXPERIMENT_ONLY_PRODUCT_GATE_HELD',negative_controls=negatives,training_phases=PHASES,holdout_phases=HOLD,regression_phases=RECHECK,guard_thresholds=GUARDS,model=result,limits=['Only three known near-body residual cases; no new male correction or all-lifespan claim.','Comparative numerical guard thresholds are not clinical ROM or deformation acceptance.','Selected core is open; no-ray/odd-ray and fully contained/continuous-time crossing remain unqualified.','No wrist/finger channel changes; forearm/shoulder offsets are bounded experiments, not a solved anatomical model.','Review crops are independently fitted for legibility, not an image-space clearance metric.'])
    (q.out/'receipt.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
if __name__=='__main__':main()
