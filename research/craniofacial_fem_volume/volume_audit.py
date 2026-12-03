"""Independent trilinear hex FEM field audit: actual upstream synthetic data only."""
import csv,hashlib,itertools,json,math,pathlib,sys
from collections import defaultdict
import numpy as np
C=np.array([[-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1],[-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1]],float)
def grad(p):
 p=np.asarray(p); g=np.empty((8,3))
 for k in range(3):
  o=[j for j in range(3) if j!=k];g[:,k]=C[:,k]*np.prod(1+C[:,o]*p[o],axis=1)/8
 return g
G=np.array([grad(p) for p in itertools.product([-1/math.sqrt(3),1/math.sqrt(3)],repeat=3)])
D=np.array([grad(p) for p in itertools.product(np.linspace(-1,1,5),repeat=3)])
def jac(x,g):return np.einsum('eni,qnj->eqij',x,g)
def run(p,out):
 out.mkdir(parents=True,exist_ok=True)
 nodes=defaultdict(dict);elems=defaultdict(dict);bundles=defaultdict(dict)
 for r in csv.DictReader((p/'nodes.csv').open()):
  k=r['case'],int(r['frame']);n=int(r['id']);assert n not in nodes[k]; assert abs(float(r['time'])-.02*k[1])<1e-6
  v=np.array([float(r[a]) for a in ('x','y','z')]);assert np.isfinite(v).all();nodes[k][n]=v
 for r in csv.DictReader((p/'elements.csv').open()):
  c=r['case'];i=int(r['id']);assert i not in elems[c];elems[c][i]=[int(r['n'+str(j)]) for j in range(8)]
 for r in csv.DictReader((p/'bundles.csv').open()):
  c=r['case'];i=int(r['id']);assert i not in bundles[c];bundles[c][i]=float(r['excitation'])
 cases=['passive','active','repeat'];assert set(nodes)=={(c,f) for c in cases for f in range(6)}
 assert elems['passive']==elems['active']==elems['repeat'];assert len(elems['passive'])==108
 assert len(bundles['passive'])==12 and all(x==0 for x in bundles['passive'].values()) and sorted(bundles['active'].values())==[0.]*8+[.15]*4 and bundles['active']==bundles['repeat']
 ids=sorted(nodes['passive',0]);assert len(ids)==208
 eids=sorted(elems['passive']);idx={n:i for i,n in enumerate(ids)};conn=np.array([[idx[n] for n in elems['passive'][e]] for e in eids])
 def points(c,f):
  assert set(nodes[c,f])==set(ids);return np.array([nodes[c,f][n] for n in ids])
 rest=points('passive',0);X=rest[conn]
 for c in cases:assert np.array_equal(points(c,0),rest)
 J0=jac(X,G);J0d=jac(X,D);det0=np.linalg.det(J0);det0d=np.linalg.det(J0d);assert min(det0.min(),det0d.min())>0
 cube=C[None,:,:];assert np.allclose(jac(cube,G),np.eye(3));assert np.allclose(np.linalg.det(jac(cube,G)).sum(),8.)
 A=np.array([[1.2,.25,0],[0,.8,0],[0,0,1.1]])
 assert np.allclose(jac(cube@A.T+np.array([3,-2,7]),D),A)
 assert np.allclose(np.linalg.det(jac(cube@A.T,G)).sum(),8*np.linalg.det(A))
 assert (np.linalg.det(jac(cube@np.diag([-1.,1.,1.]),D))<0).all()
 t=.47;Q=np.array([[math.cos(t),-math.sin(t),0],[math.sin(t),math.cos(t),0],[0,0,1]])
 assert np.allclose(np.linalg.det(jac(cube@Q.T,D)),1) and np.allclose(np.linalg.svd(jac(cube@Q.T,D),compute_uv=False),1)
 inv0=np.linalg.inv(J0d);v0=det0.sum(axis=1);assert np.allclose(v0,.001,rtol=1e-8,atol=1e-12)
 rows=[];frames=[]
 for c in cases:
  for frame in range(6):
   P=points(c,frame);x=P[conn];det=np.linalg.det(jac(x,G));jd=jac(x,D);detd=np.linalg.det(jd);F=jd@inv0;ratio=np.linalg.det(F);sv=np.linalg.svd(F,compute_uv=False);vol=det.sum(axis=1);vr=vol/v0
   assert np.isfinite(vr).all() and np.isfinite(ratio).all() and np.isfinite(sv).all()
   for i,e in enumerate(eids):rows.append({'case':c,'frame':frame,'element':e,'reference_volume_native3':float(v0[i]),'current_volume_native3':float(vol[i]),'volume_ratio':float(vr[i]),'min_sampled_detF':float(ratio[i].min()),'max_sampled_detF':float(ratio[i].max()),'min_sampled_principal_stretch':float(sv[i].min()),'max_sampled_principal_stretch':float(sv[i].max()),'nonpositive_grid_samples':int((detd[i]<=0).sum()),'nonpositive_gauss_samples':int((det[i]<=0).sum())})
   frames.append({'case':c,'frame':frame,'time_s':frame*.02,'elements':len(eids),'gauss_samples':int(det.size),'grid_samples':int(detd.size),'total_volume_ratio':float(vol.sum()/v0.sum()),'min_element_volume_ratio':float(vr.min()),'max_element_volume_ratio':float(vr.max()),'min_detF':float(ratio.min()),'max_detF':float(ratio.max()),'min_principal_stretch':float(sv.min()),'max_principal_stretch':float(sv.max()),'nonpositive_grid_samples':int((detd<=0).sum()),'nonpositive_gauss_samples':int((det<=0).sum()),'max_node_displacement_native':float(np.linalg.norm(P-rest,axis=1).max())})
   if c in ('passive','active'):
    vtc=conn[:,[4,5,6,7,0,1,2,3]]
    with (out/f'{c}-{frame:02d}.vtk').open('w') as f:
     f.write('# vtk DataFile Version 3.0\nSynthetic ToyMuscleFem actual result\nASCII\nDATASET UNSTRUCTURED_GRID\n')
     f.write(f'POINTS {len(P)} double\n');f.write('\n'.join(' '.join(format(v,'.17g') for v in x) for x in P)+'\n')
     f.write(f'CELLS {len(vtc)} {len(vtc)*9}\n');f.write('\n'.join('8 '+' '.join(str(v) for v in e) for e in vtc)+'\n')
     f.write(f'CELL_TYPES {len(vtc)}\n'+('12\n'*len(vtc)));f.write(f'CELL_DATA {len(vtc)}\n')
     for field,val in [('volume_ratio',vr),('minimum_sampled_detF',ratio.min(axis=1)),('maximum_principal_stretch',sv.max(axis=(1,2)))]:
      f.write(f'SCALARS {field} double 1\nLOOKUP_TABLE default\n'+'\n'.join(format(v,'.17g') for v in val)+'\n')
 assert len(rows)==1944
 with (out/'elements.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
 report={'schema':'oneirifact.rdte.hex-volume-audit/v1','scope':'ACTUAL_UPSTREAM_SYNTHETIC_TUTORIAL_DATA_ONLY','input_sha256':{k:hashlib.sha256((p/k).read_bytes()).hexdigest() for k in ('nodes.csv','elements.csv','bundles.csv')},'nodes':208,'elements':108,'case_frame_element_rows':len(rows),'gauss_observations':sum(s['gauss_samples'] for s in frames),'grid_observations':sum(s['grid_samples'] for s in frames),'controls':{'reference_cube':True,'affine_exact_volume':True,'rigid_rotation':True,'reflection_detected':True},'frames':frames,'limits':['Finite 125-point determinant samples per cell, not continuous positivity.','Signed trilinear hex quadrature volume; principal stretches not stress or calibrated tissue limits.','Synthetic tutorial geometry, not human anatomy.']}
 (out/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
 print('HEX_VOLUME_AUDIT '+json.dumps({'rows':len(rows),'gauss':report['gauss_observations'],'grid':report['grid_observations'],'nonpositive_samples':sum(s['nonpositive_grid_samples']+s['nonpositive_gauss_samples'] for s in frames),'final':[s for s in frames if s['frame']==5]}))
 assert all(s['nonpositive_grid_samples']==0 and s['nonpositive_gauss_samples']==0 for s in frames)
if __name__=='__main__':run(pathlib.Path(sys.argv[1]),pathlib.Path(sys.argv[2]))
