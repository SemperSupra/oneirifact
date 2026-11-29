"""Independent posed-surface RDTE. Deliberately not a clinical or production clearance solver."""
import argparse, hashlib, json, math, os, pathlib, struct
import numpy as np
from scipy.spatial.transform import Rotation, Slerp
from PIL import Image, ImageDraw, ImageFont

def sha(b): return hashlib.sha256(b).hexdigest()
def unit(v): return v/max(np.linalg.norm(v),1e-12)
def angle(a,b): return float(np.degrees(np.arccos(np.clip(unit(a)@unit(b),-1,1))))
SIDES=('L','R')
PHASES=(0,.25,.5,.75,1)
TRIALS=(4,8,12)
ELIGIBLE={'standing','walking','jogging','running','squatting','sit_to_stand'}

class Model:
 def __init__(self,b):
  self.raw=b;self.hash=sha(b)
  assert struct.unpack_from('<III',b)==(0x46546c67,2,len(b))
  l=struct.unpack_from('<I',b,12)[0];self.offset=28+l;self.g=g=json.loads(b[20:20+l]);self.bin=b[self.offset:];self.nodes=g['nodes'];s=g['skins'][0]
  self.js=s['joints'];self.names=[self.nodes[i]['name'].split('__')[-1] for i in self.js];self.n={x:i for i,x in enumerate(self.names)}
  assert len(self.js)==len(self.n)==163
  self.parents={self.js.index(c):self.js.index(i) for i in self.js for c in self.nodes[i].get('children',[]) if c in self.js}
  self.ib=self.acc(s['inverseBindMatrices']).reshape(-1,4,4).transpose(0,2,1).astype(float);self.bind=np.linalg.inv(self.ib)
  node=next(n for n in self.nodes if 'mesh' in n and n.get('skin')==0 and not n.get('extras',{}).get('oneirifact_anatomical_structure'))
  p=g['meshes'][node['mesh']]['primitives'][0];a=p['attributes'];self.p=self.acc(a['POSITION']).astype(float);self.tri=self.acc(p['indices']).reshape(-1,3).astype(int)
  self.j=np.concatenate([self.acc(a[k]) for k in sorted(a) if k.startswith('JOINTS_')],axis=1).astype(int)
  self.w=np.concatenate([self.acc(a[k]) for k in sorted(a) if k.startswith('WEIGHTS_')],axis=1).astype(float)
  assert np.max(abs(self.w.sum(1)-1))<1e-4
  self.core=self.reg(lambda n:n.startswith(('pelvis','upperleg','spine','root','lowerleg')))
  self.ct=self.tri[np.all(self.core[self.tri]>.65,axis=1)]
  self.thumb={s:np.flatnonzero(self.reg(lambda n:n.startswith('finger1-') and n.endswith('.'+s))>.5) for s in SIDES}
  self.hand={s:np.flatnonzero(self.reg(lambda n:n.endswith('.'+s) and n.startswith(('finger','metacarpal','wrist')))>.5) for s in SIDES}
  assert len(self.ct)>1000 and all(len(self.thumb[s])>20 and len(self.hand[s])>100 for s in SIDES)
  self.clips={a['name']:a for a in g['animations']}
  self.T=np.array([self.nodes[i].get('translation',[0,0,0]) for i in self.js]);self.Q=np.array([self.nodes[i].get('rotation',[0,0,0,1]) for i in self.js]);self.S=np.array([self.nodes[i].get('scale',[1,1,1]) for i in self.js])
  self.tracks={}
 def layout(self,i):
  a=self.g['accessors'][i];v=self.g['bufferViews'][a['bufferView']]
  assert 'sparse' not in a
  dt=np.dtype({5121:'u1',5123:'<u2',5125:'<u4',5126:'<f4'}[a['componentType']])
  k={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}[a['type']]
  return a,dt,k,v.get('byteOffset',0)+a.get('byteOffset',0),v.get('byteStride',k*dt.itemsize)
 def acc(self,i):
  a,dt,k,off,stride=self.layout(i)
  p=np.ndarray((a['count'],k),dtype=dt,buffer=self.bin,offset=off,strides=(stride,dt.itemsize))
  return p.astype(float)/np.iinfo(dt).max if a.get('normalized') else p
 def reg(self,fn):
  return (self.w*np.isin(self.j,[i for i,n in enumerate(self.names) if fn(n)])).sum(1)
 def delta(self,s,a):
  j=self.n['upperarm01.'+s];axis=unit(self.bind[self.parents[j],:3,:3].T@np.array([0.,0.,1.]))
  return Rotation.from_rotvec(axis*math.radians(a if s=='L' else -a))
 def pose(self,clip,f,correction=0):
  if clip not in self.tracks:
   a=self.clips[clip];tr=[];d=0
   for c in a['channels']:
    s=a['samplers'][c['sampler']];ts=self.acc(s['input']).ravel();vs=self.acc(s['output']);j=self.js.index(c['target']['node']);path=c['target']['path']
    assert s.get('interpolation','LINEAR')=='LINEAR'
    tr.append((j,path,ts,vs,Slerp(ts,Rotation.from_quat(vs)) if path=='rotation' and len(ts)>1 else None));d=max(d,float(ts[-1]))
   self.tracks[clip]=(d,tr)
  d,tr=self.tracks[clip];T=self.T.copy();Q=self.Q.copy();S=self.S.copy()
  for j,path,ts,vs,sl in tr:
   t=np.clip(f*d,ts[0],ts[-1])
   if path=='rotation':Q[j]=sl([t]).as_quat()[0] if sl else vs[0]
   elif path=='translation':T[j]=[np.interp(t,ts,vs[:,i]) for i in range(3)]
   elif path=='scale':S[j]=[np.interp(t,ts,vs[:,i]) for i in range(3)]
  M=np.tile(np.eye(4),(len(Q),1,1));M[:,:3,:3]=Rotation.from_quat(Q).as_matrix()*S[:,None,:];M[:,:3,3]=T
  if correction:
   for s in SIDES:
    j=self.n['upperarm01.'+s];M[j,:3,:3]=self.delta(s,correction).as_matrix()@M[j,:3,:3]
  W={}
  def world(j):
   if j not in W:W[j]=world(self.parents[j])@M[j] if j in self.parents else M[j]
   return W[j]
  W=np.stack([world(j) for j in range(len(Q))]);P=W@self.ib;points=np.zeros_like(self.p)
  for k in range(self.j.shape[1]):
   ok=self.w[:,k]>0;ix=self.j[ok,k]
   points[ok]+=self.w[ok,k,None]*(np.einsum('nij,nj->ni',P[ix,:3,:3],self.p[ok])+P[ix,:3,3])
  return points,W
 def derive(self,offsets):
  # Preserve all source bytes except the two explicitly admitted upper arm
  # rotation outputs per selected clip. Never mutate the original input.
  b=bytearray(self.raw);ranges=[]
  uses={}
  for a in self.g['animations']:
   for c in a['channels']:
    ix=a['samplers'][c['sampler']]['output'];uses[ix]=uses.get(ix,0)+1
  for clip,deg in offsets.items():
   assert clip in ELIGIBLE and deg in TRIALS
   a=self.clips[clip]
   for s in SIDES:
    target=self.js[self.n['upperarm01.'+s]]
    c=next(c for c in a['channels'] if c['target']=={'node':target,'path':'rotation'})
    ix=a['samplers'][c['sampler']]['output'];layout,dt,k,off,stride=self.layout(ix)
    assert uses[ix]==1 and dt==np.dtype('<f4') and k==4 and stride==16
    q=(self.delta(s,deg)*Rotation.from_quat(self.acc(ix))).as_quat().astype('<f4').tobytes()
    start=self.offset+off;end=start+len(q);assert all(end<=a or start>=z for a,z in ranges)
    ranges.append((start,end));b[start:end]=q
  start=0
  for a,z in sorted(ranges):
   assert self.raw[start:a]==b[start:a];start=z
  assert self.raw[start:]==b[start:]
  return bytes(b),ranges

def crossings(points,tris):
 # Parallel x-axis rays through posed core-only triangles. Paired closed
 # intervals can confirm penetration; no/odd crossings are UNKNOWN, not clear.
 A=tris[:,0];B=tris[:,1]-A;C=tris[:,2]-A;d=B[:,1]*C[:,2]-B[:,2]*C[:,1];ok=abs(d)>1e-12;A,B,C,d=A[ok],B[ok],C[ok],d[ok];out=[]
 for x,y,z in points:
  dy=y-A[:,1];dz=z-A[:,2];u=(dy*C[:,2]-dz*C[:,1])/d;v=(B[:,1]*dz-B[:,2]*dy)/d
  hit=(u>=-1e-9)&(v>=-1e-9)&(u+v<=1+1e-9);xs=np.sort(A[hit,0]+u[hit]*B[hit,0]+v[hit]*C[hit,0]);xs=xs[np.r_[True,np.diff(xs)>1e-7]] if len(xs) else xs
  if not len(xs) or len(xs)%2:out.append((0.,False));continue
  i=np.searchsorted(xs,x);out.append((float(min(x-xs[i-1],xs[i]-x))*1000 if i%2 else 0.,True))
 return np.asarray(out)
def measure(m,clip,f,offset=0,full=False):
 p,w=m.pose(clip,f,offset);r={};tri=p[m.ct]
 for s in SIDES:
  v=crossings(p[m.thumb[s]],tri);h=crossings(p[m.hand[s]],tri) if full else v
  J=lambda n:w[m.n[n+'.'+s],:3,3]
  r[s]=dict(thumb_mm=float(v[:,0].max()),thumb_crossing_vertices=int((v[:,0]>1).sum()),thumb_valid=int(v[:,1].sum()),thumb_total=len(v),hand_mm=float(h[:,0].max()),hand_valid=int(h[:,1].sum()),hand_total=len(h),wrist_axis_angle_deg=angle(J('wrist')-J('lowerarm01'),J('finger3-1')-J('wrist')),upper_arm_axis_to_spine_deg=angle(J('lowerarm01')-J('upperarm01'),w[m.n['spine01'],:3,3]-w[m.n['spine04'],:3,3]))
 return r,p,w
def max_metric(rows,key):return max(r[s][key] for r in rows for s in SIDES)
def selftest():
 # Two opposing planar faces: a point at x=0 is 1 m inside; outside
 # is clear for the sampled line, missing cross section is explicitly unknown.
 t=np.array([[[-1,-1,-1],[-1,1,-1],[-1,1,1]],[[-1,-1,-1],[-1,1,1],[-1,-1,1]],[[1,-1,-1],[1,1,-1],[1,1,1]],[[1,-1,-1],[1,1,1],[1,-1,1]]],float)
 a=crossings(np.array([[0,.2,.1],[2,.2,.1],[0,3,3]]),t)
 assert a.tolist()==[[1000.,1.],[0.,1.],[0.,0.]],a
 assert crossings(np.array([[0,.2,.1]]),t[:2]).tolist()==[[0.,0.]]
def panel(m,clip,f,offset,side):
 r,p,w=measure(m,clip,f,offset,True)
 im=Image.new('RGB',(480,535),'#edf1f4');d=ImageDraw.Draw(im);font=ImageFont.truetype('DejaVuSans.ttf',19);small=ImageFont.truetype('DejaVuSans.ttf',14)
 cam=Rotation.from_rotvec(np.array([0,1,0])*math.radians(12 if side=='L' else -12)).as_matrix();q=p@cam.T
 wrist=w[m.n['wrist.'+side],:3,3]@cam.T;shoulder=w[m.n['upperarm01.'+side],:3,3]@cam.T;hip=w[m.n['upperleg01.'+side],:3,3]@cam.T
 center=(shoulder+wrist)/2;center[0]=.65*wrist[0]+.35*hip[0];sc=425/max(abs(shoulder[1]-wrist[1])+.27,.58);xy=np.stack([240+(q[:,0]-center[0])*sc,275-(q[:,1]-center[1])*sc],1)
 t=m.tri;pts=q[t];N=np.cross(pts[:,1]-pts[:,0],pts[:,2]-pts[:,0]);N=N/np.maximum(np.linalg.norm(N,axis=1,keepdims=True),1e-12);shade=np.clip(.55+.45*(N@np.array([-.3,.4,.866])),.3,1)
 hand=m.reg(lambda n:n.endswith('.'+side) and n.startswith(('finger','metacarpal','wrist')));thumb=m.reg(lambda n:n.endswith('.'+side) and n.startswith('finger1-'));cols=np.tile([171,188,198],(len(t),1));cols[hand[t].mean(1)>.5]=[69,128,169];cols[thumb[t].mean(1)>.5]=[225,145,67];cols=(cols*shade[:,None]).astype(int)
 for i in np.argsort(pts[:,:,2].mean(1)):
  if xy[t[i],0].max()>=0 and xy[t[i],0].min()<=480 and xy[t[i],1].max()>=65 and xy[t[i],1].min()<=505:d.polygon([tuple(v) for v in xy[t[i]]],fill=tuple(cols[i]))
 tx=crossings(p[m.thumb[side]],p[m.ct]);ids=m.thumb[side][tx[:,0]>1]
 for x,y in xy[ids]:
  if 5<x<475 and 60<y<505:d.ellipse((x-2,y-2,x+2,y+2),fill='#dc2626')
 d.rectangle((0,0,480,62),fill='#edf1f4');d.text((12,8),('Baseline' if not offset else f'Experimental +{offset}° arm offset')+' | '+clip,font=font,fill='#172b3b')
 d.text((12,35),f"Thumb crossing {r[side]['thumb_mm']:.1f} mm; valid {r[side]['thumb_valid']}/{r[side]['thumb_total']}",font=small,fill='#172b3b')
 d.rectangle((0,506,480,535),fill='#edf1f4');d.text((12,514),'Blue hand; orange thumb; red crossing witnesses',font=small,fill='#172b3b')
 return im

def main():
 ap=argparse.ArgumentParser();ap.add_argument('source_dir',type=pathlib.Path);ap.add_argument('output_dir',type=pathlib.Path);args=ap.parse_args();args.output_dir.mkdir(parents=True,exist_ok=True);selftest()
 records=[];inputs=sorted(args.source_dir.glob('*-adult-reference-organs.glb'));assert len(inputs)==2
 for path in inputs:
  m=Model(path.read_bytes());rows=[];offsets={};worst=None
  for clip in m.clips:
   base=[measure(m,clip,f,full=True)[0] for f in PHASES];b=max_metric(base,'thumb_mm')
   row=dict(clip=clip,baseline=base,baseline_max_thumb_mm=b,status='OBSERVED_ONLY')
   if clip in ELIGIBLE and b>1:
    for deg in TRIALS:
     cand=[measure(m,clip,f,deg,False)[0] for f in PHASES]
     if max_metric(cand,'thumb_mm')>1:continue
     cand=[measure(m,clip,f,deg,True)[0] for f in PHASES]
     if max_metric(cand,'hand_mm')>1:continue
     offsets[clip]=deg;row.update(offset_deg=deg,candidate=cand,candidate_max_thumb_mm=max_metric(cand,'thumb_mm'),candidate_max_hand_mm=max_metric(cand,'hand_mm'),status='SAMPLED_NO_DETECTED_CROSSING_UNKNOWN_RAYS_HELD')
     if worst is None or b>worst[0]:
      _,i,s=max((r[s]['thumb_mm'],i,s) for i,r in enumerate(base) for s in SIDES);worst=(b,clip,PHASES[i],s,deg)
     break
    else:row['status']='RED_REMAINS_NO_BOUNDED_CANDIDATE'
   rows.append(row)
  assert any(r['baseline_max_thumb_mm']>1 for r in rows),'Expected real source penetration not reproduced'
  assert offsets,'No bounded correction produced'
  result,ranges=m.derive(offsets);derived=Model(result)
  for clip,deg in offsets.items():
   for f in PHASES:
    expected,_=m.pose(clip,f,deg);actual,_=derived.pose(clip,f)
    assert np.max(abs(expected-actual))<3e-6,'Derived GLB replay mismatch'
  assert m.raw==path.read_bytes(),'Source changed'
  name=path.stem+'-experimental-clearance.glb';(args.output_dir/name).write_bytes(result)
  b,clip,f,s,deg=worst;im=Image.new('RGB',(960,535));im.paste(panel(m,clip,f,0,s),(0,0));im.paste(panel(m,clip,f,deg,s),(480,0));png=path.stem+'-before-after.png';im.save(args.output_dir/png)
  records.append(dict(source=path.name,source_sha256=m.hash,derived=name,derived_sha256=sha(result),changed_binary_ranges=ranges,selected_offsets=offsets,samples=rows,review_png=png,review_png_sha256=sha((args.output_dir/png).read_bytes())))
  print('R283_EXPERIMENT',path.name,offsets,flush=True)
 report=dict(schema='oneirifact.r283.posed-upper-limb-experiment/v1',source_commit=os.getenv('GITHUB_SHA','LOCAL'),status='EXPERIMENT_ONLY_PRODUCTION_AND_CONTINUOUS_COLLISION_HELD',phases=PHASES,limits=['Positive paired horizontal crossing is a geometric witness, not a clinical penetration depth.','Open core/no/odd crossings remain UNKNOWN.','Constant symmetric offsets are diagnostic candidates, not natural biomechanics or a global fix.','No intentional hygiene, food, partner, swimming or support corrections.','Wrist axis angle is not clinical range or skin strain.','No shoulder/scapula or tissue model claim.'],models=records)
 (args.output_dir/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
