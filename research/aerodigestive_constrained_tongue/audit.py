import hashlib,json,math,pathlib,struct,sys,statistics
p=pathlib.Path(sys.argv[1]);g=pathlib.Path(sys.argv[2]);r=json.loads((p/'receipt.json').read_text())
def read(n,fmt,sha):
 b=(g/n).read_bytes();assert hashlib.sha256(b).hexdigest()==sha
 return struct.unpack('<'+str(len(b)//struct.calcsize(fmt))+fmt,b)
def point(x,i):return x[i*3:i*3+3]
def area(x,a,b,c):
 u=[v-w for v,w in zip(point(x,b),point(x,a))];v=[z-w for z,w in zip(point(x,c),point(x,a))]
 return math.hypot(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])/2
def metrics(a,b,idx):
 ef=set();af=set();deg=0;em=am=0.
 for k in range(0,len(idx),3):
  u,v,w=idx[k:k+3]
  for e,(i,j) in enumerate(((u,v),(v,w),(w,u))):
   x=math.dist(point(a,i),point(a,j));y=math.dist(point(b,i),point(b,j));em=max(em,abs(x-y))
   if x>1e-7 and abs(y/x-1)>.25:ef.add(k+e)
  x=area(a,u,v,w);y=area(b,u,v,w);am=max(am,abs(x-y))
  if x>1e-12:
   if abs(y/x-1)>.5:af.add(k//3)
   if y<1e-12:deg+=1
 return ef,af,deg,em,am
def close(a,b,tol=1e-10):assert abs(a-b)<=tol*max(1.,abs(a),abs(b)),(a,b)
by={(x['part_index'],x['pose_index'],x['method']):x for x in r['records']};assert len(by)==len(r['parts'])*len(r['poses'])*len(r['methods'])
for part in r['parts']:
 k=part['part_index'];base=read(f'p{k}.neutral','d',part['neutral_sha256']);idx=read(f'p{k}.indices','I',part['indices_sha256']);assert len(idx)==part['triangles']*3 and len(base)==part['vertices']*3
 for pi in range(len(r['poses'])):
  refrow=by[k,pi,'blend'];ref=read(refrow['file'],'d',refrow['sha256']);re,ra,*_=metrics(base,ref,idx)
  d2=sum((v-u)**2 for u,v in zip(base,ref))
  for method in r['methods']:
   x=by[k,pi,method];b=read(x['file'],'d',x['sha256']);ef,af,deg,em,am=metrics(base,b,idx);a2=sum((v-u)**2 for u,v in zip(base,b));dot=sum((v-u)*(w-u) for u,v,w in zip(base,b,ref))
   ratio=math.sqrt(a2/d2) if d2>1e-20 else None;cos=dot/math.sqrt(a2*d2) if a2>1e-20 and d2>1e-20 else None
   assert (len(ef),len(af),deg,len(ef-re),len(af-ra))==(x['edge_occurrence_flags'],x['area_flags'],x['new_degenerate_faces'],x['new_edge_ids'],x['new_area_ids'])
   close(em,x['max_edge_delta_m']);close(am,x['max_area_delta_m2'])
   close(max(math.dist(point(base,i),point(b,i)) for i in range(len(base)//3)),x['max_move_m'])
   if ratio is not None:close(ratio,x['norm_ratio'])
   if cos is not None:close(cos,x['cosine'])
   eligible=ratio is not None and ratio>=.90 and cos is not None and cos>=.98 and not ef-re and not af-ra and deg==0 and (len(ef)<len(re) or len(af)<len(ra))
   assert eligible==x['eligible']
summary=[]
for method in r['methods']:
 a=[x for x in r['records'] if x['method']==method and x['pose'] not in ('jaw','pucker')];held=[x for x in a if x['pose'].startswith('heldout')]
 summary.append({'method':method,'cells':len(a),'edge_flags':sum(x['edge_occurrence_flags'] for x in a),'area_flags':sum(x['area_flags'] for x in a),'new_degenerate':sum(x['new_degenerate_faces'] for x in a),'eligible':sum(x['eligible'] for x in a),'heldout_eligible':sum(x['eligible'] for x in held),'median_norm_ratio':statistics.median(x['norm_ratio'] for x in a if x['norm_ratio'] is not None),'min_cosine':min(x['cosine'] for x in a if x['cosine'] is not None),'new_edge_ids':sum(x['new_edge_ids'] for x in a),'new_area_ids':sum(x['new_area_ids'] for x in a)})
res={'scope':r['scope'],'dataset':r['dataset'],'records':len(by),'exact_cross_part_coordinate_groups':r['exact_cross_part_coordinate_groups'],'summary':summary,'graph_nodes':r['graph_nodes'],'graph_edges':r['graph_edges'],'max_graph_residual_m':{m:max(x['max_residual_m'] for x in r['graphResiduals'] if x['method']==m) for m in ['lap01','lap1','lap10']}}
(p/'independent-audit.json').write_text(json.dumps(res,indent=2)+'\n');print(json.dumps(res))
