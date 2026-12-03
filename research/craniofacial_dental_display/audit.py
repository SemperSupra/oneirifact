"""Independent exact public display stage audit before motion registration."""
import hashlib,io,json,pathlib,sys,trimesh
import numpy as np
def topology(v,f):
 uv,inv=np.unique(v,axis=0,return_inverse=True);w=inv[f]
 tr=v[f];area=np.linalg.norm(np.cross(tr[:,1]-tr[:,0],tr[:,2]-tr[:,0]),axis=1)*.5
 edges=np.concatenate([w[:,[0,1]],w[:,[1,2]],w[:,[2,0]]]);sorted_edges=np.sort(edges,axis=1)
 _,ix,cnt=np.unique(sorted_edges,axis=0,return_inverse=True,return_counts=True)
 balance=np.bincount(ix,weights=np.where(edges[:,0]<edges[:,1],1.,-1.))
 return w,{'vertices':len(v),'exact_weld_vertices':len(uv),'triangles':len(f),'boundary_edges':int((cnt==1).sum()),'nonmanifold_edges':int((cnt>2).sum()),'same_direction_double_edges':int(((cnt==2)&(balance!=0)).sum()),'degenerate_triangles_area_le_1e-14_m2':int((area<=1e-14).sum()),'duplicate_unoriented_triangles':int(len(w)-len(np.unique(np.sort(w,axis=1),axis=0)))}
def segment_hit(a,b):
 a0,a1=a[:,0],a[:,1];d=a1-a0;v0=b[:,0];e1=b[:,1]-v0;e2=b[:,2]-v0
 h=np.cross(d,e2);det=np.einsum('ij,ij->i',e1,h)
 scale=np.linalg.norm(d,axis=1)*np.linalg.norm(e1,axis=1)*np.linalg.norm(e2,axis=1)
 ok=np.abs(det)>1e-10*np.maximum(scale,1e-30); inv=np.zeros_like(det);np.divide(1,det,out=inv,where=ok)
 s=a0-v0;u=inv*np.einsum('ij,ij->i',s,h);q=np.cross(s,e1);vv=inv*np.einsum('ij,ij->i',d,q);t=inv*np.einsum('ij,ij->i',e2,q)
 eps=1e-7
 return ok&(u>eps)&(vv>eps)&(u+vv<1-eps)&(t>eps)&(t<1-eps)
def self_cross(v,f,w):
 tr=v[f];lo=tr.min(axis=1);hi=tr.max(axis=1);n=len(f);count=0;hits=[];ambiguous=0
 for i in range(0,n,128):
  a=np.arange(i,min(i+128,n))[:,None];b=np.arange(n)[None,:]
  ok=(a<b)&np.all((lo[a]<=hi[b])&(lo[b]<=hi[a]),axis=2)
  ai,bi=np.nonzero(ok);ai=ai+i
  shared=(w[ai,:,None]==w[bi,None,:]).any(axis=(1,2));ai=ai[~shared];bi=bi[~shared]
  count+=len(ai);A=tr[ai];B=tr[bi];cross=np.zeros(len(ai),bool)
  for k in range(3):
   cross|=segment_hit(A[:,[k,(k+1)%3]],B);cross|=segment_hit(B[:,[k,(k+1)%3]],A)
  hits.extend(zip(ai[cross].tolist(),bi[cross].tolist()))
  na=np.cross(A[:,1]-A[:,0],A[:,2]-A[:,0]);nb=np.cross(B[:,1]-B[:,0],B[:,2]-B[:,0]);la=np.linalg.norm(na,axis=1);lb=np.linalg.norm(nb,axis=1)
  par=np.linalg.norm(np.cross(na,nb),axis=1)<=1e-8*np.maximum(la*lb,1e-30)
  plane=np.abs(np.einsum('ij,ij->i',B[:,0]-A[:,0],na))<=1e-9*np.maximum(la,1e-30)
  ambiguous+=int((par&plane).sum())
 return {'nonadjacent_aabb_candidate_pairs':count,'strict_self_crossing_pairs':len(hits),'coplanar_candidate_pairs_unresolved':ambiguous,'first_crossing_witnesses':[list(x) for x in hits[:12]]}
def measure(v,f):
 assert np.isfinite(v).all() and f.min()>=0 and f.max()<len(v)
 w,t=topology(v,f);return {**t,**self_cross(v,f,w)}

def run(root,out):
 V=np.array([[0,0,0],[1,0,0],[0,1,0],[.2,.2,-.4],[.2,.2,.4],[.7,.1,.4]],float);F=np.array([[0,1,2],[3,4,5]])
 assert measure(V,F)['strict_self_crossing_pairs']==1
 V[3:]+=np.array([2,0,0]);assert measure(V,F)['strict_self_crossing_pairs']==0
 adj=np.array([[0,1,2],[0,2,3]]);assert measure(np.array([[0,0,0],[1,0,0],[1,1,0],[0,1,0]],float),adj)['strict_self_crossing_pairs']==0
 cat=json.loads((root/'catalog.json').read_text());male=next(x for x in cat['datasets'] if x['id']=='male')
 assert male['source_archive_sha256']=='18c2089c2878a6729515754795779fd34b59e887809646d45fa84d829e6906d9'
 ids={'FJ'+str(i) for i in range(1254,1282)};rows=[];layers=[]
 for layer in male['layers']:
  if not any(k in layer['id'] for k in ('sensory','digestive','skeletal')):continue
  p=root/pathlib.Path(layer['file']).name;raw=p.read_bytes()
  assert hashlib.sha256(raw).hexdigest()==layer['sha256']
  scene=trimesh.load(io.BytesIO(raw),file_type='glb',force='scene',process=False); found=ids.intersection(scene.graph.nodes_geometry)
  if found:layers.append({'id':layer['id'],'sha256':layer['sha256']})
  for n in sorted(found):
   tf,g=scene.graph[n];m=scene.geometry[g];v=trimesh.transform_points(m.vertices,tf);f=np.asarray(m.faces,int)
   rows.append({'id':n,'layer':layer['id'],**measure(v,f)})
 assert len(rows)==len(ids) and {r['id'] for r in rows}==ids
 rows.sort(key=lambda r:r['id'])
 summary={'teeth':len(rows),'triangles':sum(r['triangles'] for r in rows),'teeth_boundary':sum(r['boundary_edges']>0 for r in rows),'teeth_nonmanifold':sum(r['nonmanifold_edges']>0 for r in rows),'teeth_crossing':sum(r['strict_self_crossing_pairs']>0 for r in rows),'crossing_pairs':sum(r['strict_self_crossing_pairs'] for r in rows),'teeth_coplanar':sum(r['coplanar_candidate_pairs_unresolved']>0 for r in rows),'candidate_pairs':sum(r['nonadjacent_aabb_candidate_pairs'] for r in rows)}
 out.mkdir(parents=True,exist_ok=True)
 report={'schema':'oneirifact.rdte.dental-display-stage/v1','scope':'EXACT_RELEASED_R257_DISPLAY_PRE_REGISTRATION','catalog_sha256':hashlib.sha256((root/'catalog.json').read_bytes()).hexdigest(),'layers':layers,'numpy':np.__version__,'trimesh':trimesh.__version__,'summary':summary,'rows':rows,'limits':['Strict segment-interior witnesses exclude shared-vertex pairs and boundary-only touches; coplanar candidates unresolved. Not signed penetration or clinical acceptance.','No source modification or registration; exact released display geometry only.']}
 (out/'receipt.json').write_text(json.dumps(report,indent=2)+'\n');print('DENTAL_DISPLAY_STAGE '+json.dumps({'summary':summary,'crossing_teeth':[[r['id'],r['strict_self_crossing_pairs']] for r in rows if r['strict_self_crossing_pairs']]}))
if __name__=='__main__':run(pathlib.Path(sys.argv[1]),pathlib.Path(sys.argv[2]))
