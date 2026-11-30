"""R294: conservative sampled containment for a semantically selected open core.
Artificial caps are never counted as anatomical hits. No physical acceptance.
"""
import argparse, json, os, pathlib, sys, importlib.util
import numpy as np
from PIL import Image, ImageDraw, ImageFont
root=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('r293_temporal',root/'r293-jog-temporal/solve.py')
r293=importlib.util.module_from_spec(spec);spec.loader.exec_module(r293)
from triangle_holdout import Critic, FIXTURES, panel, selftest
from solve import patch
from audit import Model, SIDES, sha

EPS=1e-7
BARY=1e-8
KEY='female-late_adulthood'
FROZEN='c7e2b710743363a4b42fe1587ce4e8ebf278918ad3428d1ad610922c38fe1e38'
PHASES=r293.HELD

def edge_audit(t):
    t=np.asarray(t,dtype=int)
    if t.ndim!=2 or t.shape[1]!=3 or not len(t) or np.any(t<0) or np.any(np.diff(np.sort(t,axis=1),axis=1)==0):raise ValueError('bad topology')
    e=np.concatenate((t[:,[0,1]],t[:,[1,2]],t[:,[2,0]]))
    _,ix,c=np.unique(np.sort(e,axis=1),axis=0,return_inverse=True,return_counts=True)
    orient=np.bincount(ix,weights=np.where(e[:,0]<e[:,1],1,-1))
    if np.any(c>2) or np.any((c==2)&(orient!=0)):raise ValueError('nonmanifold or inconsistent orientation')
    return e[c[ix]==1]

def loops_for(t):
    edges=edge_audit(t)
    successor={int(a):int(b) for a,b in edges}
    if len(successor)!=len(edges) or set(successor)!=set(successor.values()):raise ValueError('boundary is not directed simple cycles')
    remaining=set(successor);loops=[]
    while remaining:
        start=min(remaining);loop=[];cur=start
        while cur in remaining:
            remaining.remove(cur);loop.append(cur);cur=successor[cur]
        if cur!=start or len(loop)<3:raise ValueError('invalid boundary cycle')
        loops.append(loop)
    return loops

def closure(t,n,loops):
    caps=[]
    for i,loop in enumerate(loops):
        for a,b in zip(loop,loop[1:]+loop[:1]):caps.append([b,a,n+i])
    c=np.array(caps,dtype=int).reshape(-1,3)
    alltri=np.concatenate((t,c))
    if len(edge_audit(alltri)):raise ValueError('closure still open')
    return c,alltri

def projected_votes(points,triangles,capmask,axis):
    # Return -1 UNKNOWN, 0 OUTSIDE, 1 INSIDE for one full axis line.
    # A no-hit line is outside only with audited closed topology.
    # Any touch of artificial caps or ambiguous projection abstains.
    ix=[i for i in range(3) if i!=axis]
    tri=np.asarray(triangles,float);points=np.asarray(points,float)
    if not np.isfinite(tri).all() or not np.isfinite(points).all():raise ValueError('nonfinite geometry')
    A=tri[:,0];B=tri[:,1]-A;C=tri[:,2]-A
    det=B[:,ix[0]]*C[:,ix[1]]-B[:,ix[1]]*C[:,ix[0]]
    good=abs(det)>1e-12
    safe=np.where(good,det,1.)
    lower=tri[:,:,ix].min(1);upper=tri[:,:,ix].max(1)
    votes=np.full(len(points),-1,dtype=np.int8);counts=np.zeros(len(points),dtype=np.int32)
    reasons=dict(cap=0,tangent_or_edge=0,odd=0,on_surface=0,empty_valid=0)
    for start in range(0,len(points),32):
        P=points[start:start+32]
        d=P[:,None,:]-A[None,:,:]
        inbbox=np.all((P[:,None,ix]>=lower[None,:,:]-EPS)&(P[:,None,ix]<=upper[None,:,:]+EPS),axis=2)
        u=(d[:,:,ix[0]]*C[None,:,ix[1]]-d[:,:,ix[1]]*C[None,:,ix[0]])/safe
        v=(B[None,:,ix[0]]*d[:,:,ix[1]]-B[None,:,ix[1]]*d[:,:,ix[0]])/safe
        hit=good[None,:]&inbbox&(u>=-BARY)&(v>=-BARY)&(u+v<=1+BARY)
        edge=hit&((u<=BARY)|(v<=BARY)|(1-u-v<=BARY))
        # Degenerate projected faces: conservative bounding-box abstention.
        grazing=(~good)[None,:]&inbbox
        cap=(hit|grazing)&capmask[None,:]
        t=A[None,:,axis]+u*B[None,:,axis]+v*C[None,:,axis]-P[:,None,axis]
        real=hit&~capmask[None,:]
        count=real.sum(1);positive=(real&(t>EPS)).sum(1)
        cap_bad=cap.any(1);edge_bad=(edge|grazing).any(1)
        on=(real&(abs(t)<=EPS)).any(1);odd=(count%2!=0)
        valid=~(cap_bad|edge_bad|on|odd)
        vote=np.where(valid,positive%2,-1).astype(np.int8)
        votes[start:start+len(P)]=vote;counts[start:start+len(P)]=count
        reasons['cap']+=int(cap_bad.sum());reasons['tangent_or_edge']+=int(edge_bad.sum())
        reasons['odd']+=int(odd.sum());reasons['on_surface']+=int(on.sum());reasons['empty_valid']+=int((valid&(count==0)).sum())
    return votes,counts,reasons

def adjudicate(v):
    inside=(v==1).sum(1);outside=(v==0).sum(1)
    return np.where((inside>=2)&(outside==0),1,np.where((outside>=2)&(inside==0),0,-1)).astype(np.int8)

def controls():
    v=np.array([[0,0,0],[1,0,0],[1,1,0],[0,1,0],[0,0,1],[1,0,1],[1,1,1],[0,1,1]],float)
    f=np.array([[0,2,1],[0,3,2],[4,5,6],[4,6,7],[0,1,5],[0,5,4],[1,2,6],[1,6,5],[2,3,7],[2,7,6],[3,0,4],[3,4,7]],int)
    assert len(edge_audit(f))==0
    p=np.array([[.23,.31,.47],[2.,.31,.47],[2,3,4],[.0,.31,.47]])
    vv=np.stack([projected_votes(p,v[f],np.zeros(len(f),bool),a)[0] for a in range(3)],axis=1)
    assert adjudicate(vv).tolist()==[1,0,0,-1],vv
    assert projected_votes(p,v[f],np.zeros(len(f),bool),0)[1][2]==0
    f0=np.delete(f,[2,3],axis=0);loops=loops_for(f0);assert list(map(len,loops))==[4]
    caps,closed=closure(f0,len(v),loops);v2=np.concatenate((v,np.array([v[x].mean(0) for x in loops])))
    capmask=np.arange(len(closed))>=len(f0)
    c,_,_=projected_votes(p,v2[closed],capmask,2)
    assert c[0]==-1
    # Inconsistent source face winding cannot be silently repaired.
    bad=f.copy();bad[0]=bad[0,::-1]
    try:edge_audit(bad)
    except ValueError:pass
    else:raise AssertionError('inconsistent orientation accepted')
    assert adjudicate(np.array([[1,0,1],[0,-1,-1],[0,0,-1]])).tolist()==[-1,-1,0]
    return dict(cube_inside='PASS',cube_outside='PASS',closed_no_hit_outside='PASS',surface_ambiguous='PASS',open_boundary_detected='PASS',artificial_cap_abstention='PASS',orientation_negative='PASS',disagreement_and_one_vote_unknown='PASS')

class Containment:
    def __init__(self,m):
        self.m=m;self.critic=Critic(m);self.core=self.critic.core
        assert len(edge_audit(m.tri))==0,'Complete exterior is not closed oriented'
        self.loops=loops_for(self.core)
        assert sorted(map(len,self.loops))==[22,22,88]
        self.caps,self.closed=closure(self.core,len(m.p),self.loops)
        self.capmask=np.arange(len(self.closed))>=len(self.core)
    def inspect(self,model,phase):
        p,w=model.pose('jogging',phase)
        points=np.concatenate((p,np.array([p[x].mean(0) for x in self.loops])))
        t=points[self.closed];surface=self.critic.inspect(p);out={};labels={}
        for side in SIDES:
            ids=self.m.hand[side];q=p[ids]
            results=[projected_votes(q,t,self.capmask,axis) for axis in range(3)]
            votes=np.stack([x[0] for x in results],axis=1);classification=adjudicate(votes)
            labels[side]=classification
            out[side]=dict(vertices=len(ids),inside=int((classification==1).sum()),outside=int((classification==0).sum()),unknown=int((classification<0).sum()),inside_thumb=int(((classification==1)&np.isin(ids,self.m.thumb[side])).sum()),surface_crossing_pairs=surface[side]['transverse_pairs'],axis_diagnostics=[x[2] for x in results],inside_vertex_ids=ids[classification==1].tolist(),unknown_vertex_ids=ids[classification<0].tolist())
            assert sum(out[side][k] for k in ('inside','outside','unknown'))==len(ids)
        return out,labels,p,w,surface

def viz(oracle,model,phase,side,title):
    out,labels,p,w,surface=oracle.inspect(model,phase)
    im=panel(model,p,w,surface,'jogging',phase,side,title)
    # Reuse the actual source-mesh render and append separate x-ray hand
    # classification view; no rendered cap interpreted as anatomical tissue.
    q=p[model.hand[side]];z=q[:,[0,1]];lo=z.min(0);hi=z.max(0);span=np.maximum(hi-lo,1e-6);scale=min(440/span[0],240/span[1])
    xy=np.column_stack([270+(z[:,0]-(lo[0]+hi[0])/2)*scale,720-(z[:,1]-(lo[1]+hi[1])/2)*scale])
    result=Image.new('RGB',(540,885),'#e9eef2');result.paste(im,(0,0));d=ImageDraw.Draw(result);font=ImageFont.truetype('DejaVuSans.ttf',15)
    cls=labels[side];colors={1:'#c21d2a',0:'#24784c',-1:'#c28d27'}
    for i in np.argsort(q[:,2]):
        x,y=xy[i];d.ellipse((x-1.5,y-1.5,x+1.5,y+1.5),fill=colors[int(cls[i])])
    r=out[side];d.text((10,590),f"Containment x-ray: {r['inside']} inside | {r['outside']} outside | {r['unknown']} unknown",font=font,fill='#172b3b')
    d.text((10,862),'Red inside | green outside | amber unknown; cap-free consensus',font=font,fill='#172b3b')
    return result

def summary(rows,field):
    v=[r[field][s] for r in rows for s in SIDES]
    return dict(side_samples=len(v),vertices=sum(x['vertices'] for x in v),inside=sum(x['inside'] for x in v),outside=sum(x['outside'] for x in v),unknown=sum(x['unknown'] for x in v),inside_side_samples=sum(x['inside']>0 for x in v),surface_crossing_side_samples=sum(x['surface_crossing_pairs']>0 for x in v))

def main():
    p=argparse.ArgumentParser();p.add_argument('inputs',type=pathlib.Path);p.add_argument('out',type=pathlib.Path);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    negative=controls();path=a.inputs/(KEY+'-adult-reference-organs.glb')
    orig=Model(path.read_bytes());expected,r283_sha,offsets=FIXTURES[KEY];assert orig.hash==expected
    r283=Model(orig.derive(offsets)[0]);assert r283.hash==r283_sha
    prior=Model(patch(Model(patch(r283,'walking',2,3)[0]),'jogging',2,3)[0]);assert prior.hash==r293.R291_SHA
    candidate=Model(r293.derive(prior,2,3,1)[0]);assert candidate.hash==FROZEN
    oracle=Containment(prior);rows=[]
    for phase in PHASES:
        before=oracle.inspect(prior,phase)[0];after=oracle.inspect(candidate,phase)[0]
        rows.append(dict(phase=phase,prior=before,candidate=after))
        print('R294_PHASE',phase,[(s,before[s]['inside'],after[s]['inside'],after[s]['unknown']) for s in SIDES],flush=True)
    b=summary(rows,'prior');c=summary(rows,'candidate');assert b['vertices']==c['vertices']
    _,_,f,s=max((r['candidate'][s]['inside'],r['prior'][s]['inside'],r['phase'],s) for r in rows for s in SIDES)
    im=Image.new('RGB',(1080,885));im.paste(viz(oracle,prior,f,s,'Frozen R291'),(0,0));im.paste(viz(oracle,candidate,f,s,'Frozen R293'),(540,0))
    image=a.out/'r294-containment-comparison.png';im.save(image)
    verdict='CONTAINMENT_RED' if c['inside'] else 'NO_CONSENSUS_INSIDE_SAMPLED_ONLY_UNKNOWN_REMAINS' if c['unknown'] else 'SAMPLED_PROXY_CONTAINMENT_CLEAR_CONTINUOUS_AND_ANATOMICAL_HELD'
    report=dict(schema='oneirifact.r294.sampled-core-containment/v1',source_commit=os.getenv('GITHUB_SHA','LOCAL'),source_sha256=orig.hash,r291_sha256=prior.hash,r293_sha256=candidate.hash,negative_controls=negative,source_topology=dict(exterior_triangles=len(prior.tri),exterior_boundary_edges=0,core_triangles=len(oracle.core),boundary_loop_sizes=sorted(map(len,oracle.loops)),artificial_cap_triangles=len(oracle.caps),closed_proxy_boundary_edges=0),phases=PHASES,prior=b,candidate=c,rows=rows,image=image.name,image_sha256=sha(image.read_bytes()),image_phase=f,image_side=s,verdict=verdict,limits=['Artificial caps are topological only; no anatomy inferred.','Cap-intersecting, tangent, shared-edge, odd-count and disagreeing rays abstain.','Consensus classification uses two or more valid axis rays; independent from paired-axis diagnostic, not clinical truth.','Only selected hand vertices vs selected torso/leg core at 32 sampled phases; no full-surface containment or continuous collision guarantee.','No correction tuning or new product model.'])
    (a.out/'receipt.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print('R294_RESULT',b,c,verdict,flush=True)
if __name__=='__main__':main()
