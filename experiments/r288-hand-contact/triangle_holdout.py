"""R288: independent sampled triangle intersection critic for actual R283 assets.
Diagnostic only. No closed-volume, continuous collision, or physical contact claim.
"""
import argparse, hashlib, json, os, pathlib, sys
import numpy as np
from scipy.spatial import cKDTree
from PIL import Image, ImageDraw, ImageFont
from scipy.spatial.transform import Rotation
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'r283-upper-limb'))
from audit import Model, SIDES, sha

# Frozen R283 verified original/derived artifact identities and offsets.
FIXTURES={
'male-early_adulthood':('ba0b7a0db5d0d142173990647239abbb7b993ed7bc168c1357fdbb8883d00208','9362212391a16432b2650f29f6e1e2c1ea89585dfa6c3b1163aeb6014bffb1d5',dict(standing=8,sit_to_stand=8,squatting=8,walking=8,jogging=8,running=8)),
'male-late_adulthood':('271c757c4c250fd1f10d2a37fb34f840db57fe051c84be5c373672ad230679d7','e6594029990812ec5f9147b48c08bd3d096987ef6665828bec884d81f4b56902',dict(standing=8,sit_to_stand=8,squatting=8,walking=8,jogging=8,running=8)),
'female-early_adulthood':('c3a5a7b1de632f610da45786e53ded5bd1e5db912f8c9ca26969fd16c67f48c9','633b73d3d357f32efc39f749703aeae5fc14193f1ca0cf6c0bd68f8f42e776bb',dict(standing=8,sit_to_stand=12,squatting=8,walking=8,jogging=8,running=8)),
'female-late_adulthood':('4ff66aa40c982d35c83facb2a1a67c440bfc7df02a41005e1493521d567e800a','198b2ba42da78b984e3ca8c2812bfd525cae3a19afd6819d16861ae9423a16af',dict(standing=4,sit_to_stand=12,squatting=12,walking=8,running=12))
}
CLIPS=('standing','sit_to_stand','squatting','walking','jogging','running')
PHASES=tuple(i/16 for i in range(1,16,2)) # no selection frames
EPS=1e-7 # metres; numerical tolerance, NOT biological tolerance
PAIR_BUDGET=300000

def classify(A,B):
    # Vectorized triangle separating-axis test including in-plane axes for
    # coplanar triangles. 0=separated, 1=transverse crossing, 2=touch/ambiguous,
    # 3=degenerate (unqualified). All axes normalized before metric tolerance.
    A=np.asarray(A,dtype=float);B=np.asarray(B,dtype=float)
    if A.shape!=B.shape or A.ndim!=3 or A.shape[1:]!=(3,3) or not np.isfinite(A).all() or not np.isfinite(B).all():raise ValueError('Invalid triangle pair data')
    ea=np.roll(A,-1,axis=1)-A;eb=np.roll(B,-1,axis=1)-B
    na=np.cross(ea[:,0],ea[:,1]);nb=np.cross(eb[:,0],eb[:,1])
    la=np.linalg.norm(na,axis=1);lb=np.linalg.norm(nb,axis=1)
    bad=(la<=1e-12)|(lb<=1e-12)
    na=na/np.maximum(la[:,None],1e-30);nb=nb/np.maximum(lb[:,None],1e-30)
    cross=np.cross(ea[:,:,None,:],eb[:,None,:,:]).reshape(-1,9,3)
    axes=np.concatenate((na[:,None,:],nb[:,None,:],cross,np.cross(na[:,None,:],ea),np.cross(nb[:,None,:],eb)),axis=1)
    norm=np.linalg.norm(axes,axis=2);axes=axes/np.maximum(norm[:,:,None],1e-30)
    # Translate by common origin for stable projection of small features.
    org=A[:,0:1];X=A-org;Y=B-org
    pa=np.einsum('pvc,pac->pav',X,axes);pb=np.einsum('pvc,pac->pav',Y,axes)
    sep=np.any((norm>1e-14)&((pa.max(2)<pb.min(2)-EPS)|(pb.max(2)<pa.min(2)-EPS)),axis=1)
    da=np.einsum('pvc,pc->pv',A-B[:,0:1],nb);db=np.einsum('pvc,pc->pv',B-A[:,0:1],na)
    transverse=(da.min(1)<-EPS)&(da.max(1)>EPS)&(db.min(1)<-EPS)&(db.max(1)>EPS)
    return np.where(bad,3,np.where(sep,0,np.where(transverse,1,2))).astype(np.uint8)

def selftest():
    a=np.array([[0,0,0],[2,0,0],[0,2,0]],float)
    # Neither triangle needs to contain an entire vertex of the other.
    b=np.array([[.5,-.2,-1],[.5,1.2,1],[.5,1.2,-1]],float)
    c=a+[0,0,1]
    d=np.array([[1.4,1.4,0],[2,1.4,0],[1.4,2,0]],float)
    e=a*.5+[.2,.2,0];f=a.copy();f[2]=f[1]
    g=np.array([[2,0,0],[3,0,1],[3,1,1]],float)
    got=classify(np.repeat(a[None,:,:],6,axis=0),np.stack([b,c,d,e,f,g])).tolist()
    assert got==[1,0,0,2,3,2],got
    # Orientation, winding and rigid transform invariance.
    R=Rotation.from_euler('xyz',[23,47,-11],degrees=True).as_matrix()
    q=np.stack([b,c,d,e,f,g]);a6=np.repeat(a[None,:,:],6,axis=0)
    assert classify(a6[:,::-1]@R.T+3,q[:,::-1]@R.T+3).tolist()==got
    assert classify(q,a6).tolist()==got
    return dict(transverse='PASS',parallel_disjoint='PASS',coplanar_disjoint='PASS',coplanar_overlap_ambiguous='PASS',degenerate_held='PASS',edge_touch_ambiguous='PASS',orientation_rigid_invariance='PASS')

def topo(tris):
    e=np.sort(np.concatenate([tris[:,[0,1]],tris[:,[1,2]],tris[:,[2,0]]]),axis=1)
    _,n=np.unique(e,axis=0,return_counts=True)
    return dict(boundary_edges=int((n==1).sum()),nonmanifold_edges=int((n>2).sum()),closed=bool(np.all(n==2)))

class Critic:
    def __init__(self,m):
        self.m=m;self.core_ids=np.flatnonzero(np.all(m.core[m.tri]>.65,axis=1));self.core=m.tri[self.core_ids]
        self.hands={s:np.flatnonzero(np.any(np.isin(m.tri,m.hand[s]),axis=1)) for s in SIDES}
        self.thumbs={s:np.any(np.isin(m.tri,m.thumb[s]),axis=1) for s in SIDES}
        assert len(self.core)>1000 and all(len(x)>100 for x in self.hands.values())
        self.topology=topo(self.core)
    def inspect(self,points):
        C=points[self.core];center=C.mean(1);r=np.max(np.linalg.norm(C-center[:,None,:],axis=2),axis=1)
        tree=cKDTree(center);cmin=C.min(1);cmax=C.max(1);out={}
        for s in SIDES:
            ids=self.hands[s];H=points[self.m.tri[ids]];hc=H.mean(1);hr=np.max(np.linalg.norm(H-hc[:,None,:],axis=2),axis=1)
            hits=tree.query_ball_point(hc,hr+r.max()+EPS)
            total=sum(map(len,hits));assert total<=PAIR_BUDGET,'Broadphase budget exceeded'
            i=np.repeat(np.arange(len(H)),[len(x) for x in hits]);j=np.array([a for h in hits for a in h],dtype=int)
            if len(i):
                ok=np.all(H.min(1)[i]<=cmax[j]+EPS,axis=1)&np.all(cmin[j]<=H.max(1)[i]+EPS,axis=1)
                i,j=i[ok],j[ok]
                # Shared topology is not a self-intersection witness.
                adj=np.any(self.m.tri[ids[i],:,None]==self.core[j,None,:],axis=(1,2))
                adjacent=int(adj.sum());i,j=i[~adj],j[~adj]
            else:adjacent=0
            classes=classify(H[i],C[j]) if len(i) else np.array([],dtype=np.uint8)
            cross=(classes==1);amb=(classes==2);deg=(classes==3)
            hp=ids[i[cross]];cp=self.core_ids[j[cross]]
            examples=[[int(x),int(y)] for x,y in zip(hp[:20],cp[:20])]
            out[s]=dict(pairs_broadphase=int(total),pairs_narrowphase=len(i),adjacent_ignored=adjacent,transverse_pairs=int(cross.sum()),thumb_transverse_pairs=int(self.thumbs[s][hp].sum()),ambiguous_touch_pairs=int(amb.sum()),degenerate_pairs=int(deg.sum()),hand_triangles=len(ids),core_triangles=len(C),crossing_hand_triangles=np.unique(hp).tolist(),crossing_core_triangles=np.unique(cp).tolist(),examples=examples,status='FAIL_TRANSVERSE_SURFACE_CROSSING' if cross.any() else 'UNKNOWN_TOUCH_OR_DEGENERATE' if amb.any() or deg.any() else 'NO_DETECTED_SURFACE_CROSSING_AT_SAMPLE_ONLY')
        return out

def panel(m,points,w,rows,clip,phase,side,label):
    # Actual triangles, cropped to selected hand/hip, collision witnesses red.
    im=Image.new('RGB',(540,580),'#e9eef2');d=ImageDraw.Draw(im)
    font=ImageFont.truetype('DejaVuSans.ttf',17);small=ImageFont.truetype('DejaVuSans.ttf',13)
    cam=Rotation.from_rotvec(np.array([0,1,0])*np.radians(17 if side=='L' else -17)).as_matrix()
    q=points@cam.T;wrist=w[m.n['wrist.'+side],:3,3]@cam.T;hip=w[m.n['upperleg01.'+side],:3,3]@cam.T
    center=(wrist+hip)/2;scale=420/max(np.linalg.norm(wrist-hip)+.25,.45)
    xy=np.stack([270+(q[:,0]-center[0])*scale,310-(q[:,1]-center[1])*scale],axis=1)
    t=m.tri;pts=q[t];norm=np.cross(pts[:,1]-pts[:,0],pts[:,2]-pts[:,0]);norm=norm/np.maximum(np.linalg.norm(norm,axis=1,keepdims=True),1e-12)
    shade=np.clip(.62+.36*(norm@np.array([-.3,.4,.866])),.3,1)
    cols=np.tile([174,189,199],(len(t),1));cols[np.any(np.isin(t,m.hand[side]),axis=1)]=[62,135,184]
    cols[np.any(np.isin(t,m.thumb[side]),axis=1)]=[230,154,65];cols=(cols*shade[:,None]).astype(int)
    for i in np.argsort(pts[:,:,2].mean(1)):
        p=xy[t[i]]
        if p[:,0].max()>=0 and p[:,0].min()<=540 and p[:,1].max()>=70 and p[:,1].min()<=550:d.polygon([tuple(v) for v in p],fill=tuple(cols[i]))
    rec=rows[side]
    for i in rec['crossing_hand_triangles']+rec['crossing_core_triangles']:
        p=xy[t[i]];d.line([tuple(v) for v in np.vstack([p,p[0]])],fill='#d9202a',width=2)
    d.rectangle((0,0,540,72),fill='#e9eef2');d.text((12,8),label+' | '+clip+' | '+side,font=font,fill='#172b3b')
    d.text((12,32),f"Phase {phase:.4f}; transverse pairs {rec['transverse_pairs']}; thumb {rec['thumb_transverse_pairs']}",font=small,fill='#172b3b')
    d.text((12,51),f"Ambiguous {rec['ambiguous_touch_pairs']}; degenerate {rec['degenerate_pairs']}",font=small,fill='#172b3b')
    d.rectangle((0,551,540,580),fill='#e9eef2');d.text((12,558),'Red: actual intersecting triangle outlines (x-ray overlay)',font=small,fill='#172b3b')
    return im

def main():
    ap=argparse.ArgumentParser();ap.add_argument('inputs',type=pathlib.Path);ap.add_argument('out',type=pathlib.Path);a=ap.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    negatives=selftest();records=[];paths=sorted(a.inputs.glob('*-adult-reference-organs.glb'));assert len(paths)==2
    for path in paths:
        key=path.name.removesuffix('-adult-reference-organs.glb');expected,prior_derived,offsets=FIXTURES[key]
        m=Model(path.read_bytes());assert m.hash==expected,'Exact original source GLB required'
        candidate_bytes,_=m.derive(offsets);candidate=Model(candidate_bytes)
        assert candidate.hash==prior_derived,'Exact previously selected candidate bytes required'
        critic=Critic(m);assert np.array_equal(m.tri,candidate.tri)
        rows=[];best=None
        for clip in CLIPS:
            for phase in PHASES:
                p,w=m.pose(clip,phase);q,z=candidate.pose(clip,phase)
                base=critic.inspect(p);trial=critic.inspect(q)
                for s in SIDES:
                    score=(trial[s]['transverse_pairs'],base[s]['transverse_pairs'])
                    if best is None or score>best[0]:best=(score,clip,phase,s)
                rows.append(dict(clip=clip,phase=phase,correction_deg=offsets.get(clip,0),baseline=base,candidate=trial))
        _,clip,phase,s=best;p,w=m.pose(clip,phase);q,z=candidate.pose(clip,phase)
        image=Image.new('RGB',(1080,580));image.paste(panel(m,p,w,critic.inspect(p),clip,phase,s,'Original'),(0,0));image.paste(panel(m,q,z,critic.inspect(q),clip,phase,s,'Frozen R283 candidate'),(540,0))
        png=a.out/(key+'-triangle-holdout.png');image.save(png)
        def totals(which):
            return dict(transverse_pairs=sum(r[which][s]['transverse_pairs'] for r in rows for s in SIDES),thumb_pairs=sum(r[which][s]['thumb_transverse_pairs'] for r in rows for s in SIDES),crossing_side_samples=sum(r[which][s]['transverse_pairs']>0 for r in rows for s in SIDES),ambiguous_side_samples=sum((r[which][s]['ambiguous_touch_pairs']+r[which][s]['degenerate_pairs'])>0 for r in rows for s in SIDES))
        rec=dict(model=key,source_sha256=m.hash,candidate_sha256=candidate.hash,offsets=offsets,core_topology=critic.topology,baseline=totals('baseline'),candidate=totals('candidate'),new_crossing_side_samples=sum(r['baseline'][s]['transverse_pairs']==0 and r['candidate'][s]['transverse_pairs']>0 for r in rows for s in SIDES),samples=rows,image=png.name,image_sha256=sha(png.read_bytes()),verdict='PRODUCT_CLEARANCE_NOT_QUALIFIED')
        records.append(rec);print('R288_ACTUAL_HOLDOUT',key,rec['baseline'],rec['candidate'],flush=True)
    assert sum(r['baseline']['crossing_side_samples'] for r in records)>0,'Expected actual baseline crossing not reproduced'
    report=dict(schema='oneirifact.r288.hand-contact-holdout/v1',source_commit=os.getenv('GITHUB_SHA','LOCAL'),status='DIAGNOSTIC_EXECUTED_PRODUCT_GATE_HELD',negative_controls=negatives,phases=PHASES,models=records,limits=['Actual posed triangle intersections on selected hand/core regions only.','Transverse crossing is a geometric failure; touching and degenerate pairs are ambiguous.','Open selected core, possible completely contained hand and between-sample motion remain unqualified.','No claim of continuous collision detection, full body, tissue physics, wrist or shoulder validation.','Frozen symmetric R283 offsets are experiments; no production correction.'])
    (a.out/'receipt.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
if __name__=='__main__':main()
