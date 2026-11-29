"""Actual full-influence GLB surface-crossing diagnostic (read-only).

BVH overlap is only candidate generation. Confirmed transverse crossings use a
separate triangle-plane/interval test, following the geometric construction in
Moller (1997), https://fileadmin.cs.lth.se/cs/Personal/Tomas_Akenine-Moller/code/tritri_tam.pdf.
No copied reference implementation, physics solver, contact force or depth claim.
Run using the qualified Blender Python runtime for its BVH implementation:
  blender -b --factory-startup -P contact_audit.py -- --model FILE --output JSON
"""
import argparse, collections, copy, hashlib, json, math, struct, sys, time
from pathlib import Path
import numpy as np
try:
    from mathutils.bvhtree import BVHTree
except ImportError:
    BVHTree = None

EPSILON_M = 1e-6

def sha(raw): return hashlib.sha256(raw).hexdigest()
def rotation(q):
    q=np.asarray(q,float);q=q/np.linalg.norm(q);x,y,z,w=q
    return np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)], [2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)], [2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]])
def slerp(a,b,t):
    a=np.asarray(a,float);b=np.asarray(b,float);dot=float(a@b)
    if dot<0:b=-b;dot=-dot
    if dot>.9995:q=a+(b-a)*t;return q/np.linalg.norm(q)
    angle=math.acos(float(np.clip(dot,-1,1)));return (math.sin((1-t)*angle)*a+math.sin(t*angle)*b)/math.sin(angle)

def barycentric(p,t):
    u=t[1]-t[0];v=t[2]-t[0];w=p-t[0];a=u@u;b=u@v;c=v@v;d=w@u;e=w@v;den=a*c-b*b
    if abs(den)<1e-26:return None
    beta=(c*d-b*e)/den;gamma=(a*e-b*d)/den
    return [float(1-beta-gamma),float(beta),float(gamma)]

def plane_section(triangle,distances,eps):
    points=[]
    for i in range(3):
        if abs(distances[i])<=eps:points.append(triangle[i])
        j=(i+1)%3
        if distances[i]*distances[j]<0:
            points.append(triangle[i]+(triangle[j]-triangle[i])*(distances[i]/(distances[i]-distances[j])))
    return points

def coplanar_overlap(a,b,normal,eps):
    """Projected convex-polygon clipping, with area reported separately."""
    axis=int(np.argmax(np.abs(normal)));keep=[i for i in range(3) if i!=axis];aa=a[:,keep];bb=b[:,keep]
    cross=lambda u,v:float(u[0]*v[1]-u[1]*v[0])
    orientation=1 if cross(bb[1]-bb[0],bb[2]-bb[0])>=0 else -1
    polygon=[p.copy() for p in aa]
    for i in range(3):
        start,end=bb[i],bb[(i+1)%3];edge=end-start;out=[]
        if not polygon:break
        for p,q in zip(polygon,polygon[1:]+polygon[:1]):
            dp=orientation*cross(edge,p-start);dq=orientation*cross(edge,q-start);tol=eps*np.linalg.norm(edge)
            pin=dp>=-tol;qin=dq>=-tol
            if pin:out.append(p)
            if pin!=qin and abs(dp-dq)>1e-30:out.append(p+(q-p)*(dp/(dp-dq)))
        polygon=out
    if len(polygon)<3:return 0.0
    area=abs(sum(cross(polygon[i],polygon[(i+1)%len(polygon)]) for i in range(len(polygon))))*.5
    return area/max(abs(normal[axis]),1e-15)

def triangle_relation(a,b,eps=EPSILON_M):
    """Positive segment overlap with strict plane straddling is a crossing.

    Near-plane, point/edge touch and coplanar surface overlap are not counted as
    penetration. Epsilon is a declared numerical length band, not a tissue gap.
    """
    a=np.asarray(a,float);b=np.asarray(b,float)
    if a.shape!=(3,3) or b.shape!=(3,3) or not np.isfinite(a).all() or not np.isfinite(b).all() or not np.isfinite(eps) or eps<=0:
        raise ValueError('Expected two finite triangles and a positive numerical length tolerance')
    na=np.cross(a[1]-a[0],a[2]-a[0]);nb=np.cross(b[1]-b[0],b[2]-b[0]);la=np.linalg.norm(na);lb=np.linalg.norm(nb)
    if la<1e-16 or lb<1e-16:return {'kind':'DEGENERATE_TRIANGLE_HOLD'}
    na/=la;nb/=lb;da=(a-b[0])@nb;db=(b-a[0])@na
    if np.min(da)>eps or np.max(da)<-eps or np.min(db)>eps or np.max(db)<-eps:return {'kind':'DISJOINT_PLANES'}
    line=np.cross(na,nb);size=np.linalg.norm(line)
    if size<1e-10:
        if max(float(np.max(np.abs(da))),float(np.max(np.abs(db))))>eps:return {'kind':'PARALLEL_DISJOINT'}
        area=coplanar_overlap(a,b,na,eps)
        return {'kind':'COPLANAR_OVERLAP_HOLD' if area>eps*eps else 'COPLANAR_BOUNDARY_TOUCH_OR_DISJOINT', 'projected_overlap_area_m2':area}
    strict=np.min(da)<-eps and np.max(da)>eps and np.min(db)<-eps and np.max(db)>eps
    # A strict crossing uses the mathematical plane section. Treating a near-
    # plane vertex as on-plane can incorrectly lengthen the overlap interval.
    section_epsilon=0. if strict else eps
    line/=size;sa=plane_section(a,da,section_epsilon);sb=plane_section(b,db,section_epsilon)
    if len(sa)<2 or len(sb)<2:return {'kind':'POINT_TOUCH_OR_TOLERANCE_BAND'}
    # Common local origin reduces cancellation in translated/paired scenes.
    origin=a[0];pa=np.array([(p-origin)@line for p in sa]);pb=np.array([(p-origin)@line for p in sb]);lo=max(float(pa.min()),float(pb.min()));hi=min(float(pa.max()),float(pb.max()))
    if hi<lo-eps:return {'kind':'DISJOINT_INTERVALS'}
    if not strict or hi-lo<=eps:return {'kind':'BOUNDARY_TOUCH_OR_TOLERANCE_BAND','interval_overlap_m':max(0.,hi-lo)}
    ref=sa[int(np.argmin(pa))];start=ref+line*(lo-float(pa.min()));end=ref+line*(hi-float(pa.min()));middle=(start+end)*.5
    ba=barycentric(middle,a);bb=barycentric(middle,b)
    assert ba is not None and bb is not None and min(ba+bb)>-1e-5,('Invalid crossing witness',ba,bb)
    return {'kind':'TRANSVERSE_INTERIOR_CROSSING','segment_length_m':hi-lo,'segment_start_m':start.tolist(),'segment_end_m':end.tolist(),'midpoint_barycentric_a':ba,'midpoint_barycentric_b':bb,'signed_vertex_distances_to_other_plane_m':[da.tolist(),db.tolist()]}

class GLB:
    """Independent NumPy replay of every original skin influence."""
    def __init__(self,filename,include_rigid_props=False):
        self.raw=Path(filename).read_bytes();magic,version,total=struct.unpack_from('<4sII',self.raw);assert (magic,version,total)==(b'glTF',2,len(self.raw))
        n,tag=struct.unpack_from('<I4s',self.raw,12);assert tag==b'JSON';self.doc=json.loads(self.raw[20:20+n]);size,tag=struct.unpack_from('<I4s',self.raw,20+n);assert tag==b'BIN\0' and size+28+n==len(self.raw);self.binary=memoryview(self.raw)[28+n:];self.cache={};self.parents={c:i for i,node in enumerate(self.doc['nodes']) for c in node.get('children',[])}
        self.meshes=[]
        for node_id,node in enumerate(self.doc['nodes']):
            if 'mesh' not in node or ('skin' not in node and not include_rigid_props):continue
            skin=self.doc['skins'][node['skin']] if 'skin' in node else None
            names=[self.doc['nodes'][i].get('name','').split('__')[-1] for i in skin['joints']] if skin else []
            for primitive_index,p in enumerate(self.doc['meshes'][node['mesh']]['primitives']):
                assert p.get('mode',4)==4 and not p.get('targets');attrs=p['attributes'];position=self.accessor(attrs['POSITION']).astype(float);triangles=self.accessor(p['indices']).reshape(-1,3).astype(np.int32)
                if skin is None:
                    self.meshes.append({'node':node_id,'skin':None,'primitive':primitive_index,'name':node.get('name',''),'kind':'RIGID_PROP','position':position,'triangles':triangles,'joints':np.zeros((len(position),0),np.int32),'weights':np.zeros((len(position),0)),'bone_names':[]})
                    continue
                sets=[];i=0
                while 'JOINTS_'+str(i) in attrs:sets.append((self.accessor(attrs['JOINTS_'+str(i)]).astype(np.int32),self.accessor(attrs['WEIGHTS_'+str(i)]).astype(float)));i+=1
                assert len(sets)==3,'All three original influence sets are required';joints=np.concatenate([x[0] for x in sets],axis=1);weights=np.concatenate([x[1] for x in sets],axis=1);assert (weights>0).sum(axis=1).max()==9
                self.meshes.append({'node':node_id,'skin':node['skin'],'primitive':primitive_index,'name':node.get('name',''),'kind':'SKINNED_EXTERIOR','position':position,'triangles':triangles,'joints':joints,'weights':weights,'bone_names':names,'equivalence':self.source_equivalence(position,joints,weights)})
        bodies=[m for m in self.meshes if m['skin'] is not None]
        assert bodies,'No actual skinned exterior meshes'
        assert len({m['skin'] for m in bodies})==len(bodies), 'This admitted exterior contract requires exactly one indexed primitive per actor skin; multi-part self-adjacency is not qualified'
        for mesh in self.meshes:
            assert np.isfinite(mesh['position']).all() and np.isfinite(mesh['weights']).all()
            if mesh['skin'] is not None:
                assert np.min(mesh['weights'])>=0 and np.max(abs(mesh['weights'].sum(1)-1.))<5e-6
                assert mesh['joints'].min()>=0 and mesh['joints'].max()<len(mesh['bone_names'])
            assert mesh['triangles'].min()>=0 and mesh['triangles'].max()<len(mesh['position'])
        self.animations={a.get('name','animation-'+str(i)):a for i,a in enumerate(self.doc.get('animations',[]))}
    def accessor(self,index):
        if index in self.cache:return self.cache[index]
        a=self.doc['accessors'][index];v=self.doc['bufferViews'][a['bufferView']];assert not a.get('sparse') and v.get('buffer',0)==0
        width={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}[a['type']];dt=np.dtype({5120:'i1',5121:'u1',5122:'<i2',5123:'<u2',5125:'<u4',5126:'<f4'}[a['componentType']]);offset=v.get('byteOffset',0)+a.get('byteOffset',0);stride=v.get('byteStride',width*dt.itemsize)
        data=np.ndarray((a['count'],width),dtype=dt,buffer=self.binary,offset=offset,strides=(stride,dt.itemsize)).copy()
        if a.get('normalized'):data=np.maximum(data.astype(float)/{5120:127,5121:255,5122:32767,5123:65535}[a['componentType']],-1)
        self.cache[index]=data;return data
    @staticmethod
    def source_equivalence(position,joints,weights):
        # Exact same rest point AND exact same complete skin field are required.
        # Mere source coincidence with different motion is not an adjacency.
        lookup={};out=np.empty(len(position),np.int32)
        for i,(p,j,w) in enumerate(zip(position,joints,weights)):
            influence=tuple(sorted((int(a),float(b)) for a,b in zip(j,w) if b>0));key=(tuple(p),influence)
            if key not in lookup:lookup[key]=len(lookup)
            out[i]=lookup[key]
        return out
    def duration(self,name):
        return max(float(self.accessor(s['input'])[-1,0]) for s in self.animations[name]['samplers'])
    def pose(self,name,t):
        values=copy.deepcopy(self.doc['nodes'])
        if name is not None:
            animation=self.animations[name]
            for c in animation['channels']:
                s=animation['samplers'][c['sampler']];kind=s.get('interpolation','LINEAR');assert kind in ('LINEAR','STEP')
                # The GLB stores float32 samples; interpolation itself must use
                # float64 like the independent JS oracle. NumPy otherwise
                # retains float32 when multiplying by a Python scalar.
                times=self.accessor(s['input'])[:,0].astype(np.float64)
                data=self.accessor(s['output']).astype(np.float64)
                i=int(np.clip(np.searchsorted(times,t,side='right')-1,0,len(times)-1));j=min(i+1,len(times)-1)
                alpha=0. if i==j or kind=='STEP' else float(np.clip((t-times[i])/(times[j]-times[i]),0,1))
                target=c['target'];assert target['path'] in ('translation','rotation','scale')
                value=slerp(data[i],data[j],alpha) if target['path']=='rotation' else data[i]*(1-alpha)+data[j]*alpha
                values[target['node']][target['path']]=value
        worlds={}
        def world(i):
            if i in worlds:return worlds[i]
            n=values[i]
            if 'matrix' in n:m=np.asarray(n['matrix'],float).reshape(4,4).T
            else:m=np.eye(4);m[:3,:3]=rotation(n.get('rotation',[0,0,0,1]))@np.diag(n.get('scale',[1,1,1]));m[:3,3]=n.get('translation',[0,0,0])
            worlds[i]=world(self.parents[i])@m if i in self.parents else m;return worlds[i]
        palettes=[]
        for skin in self.doc['skins']:
            inverse=self.accessor(skin['inverseBindMatrices']).reshape(-1,4,4).transpose(0,2,1);palettes.append(np.array([world(node)@inverse[i] for i,node in enumerate(skin['joints'])]))
        result=[]
        for mesh in self.meshes:
            p=mesh['position']
            if mesh['skin'] is None:
                matrix=world(mesh['node']);result.append(p@matrix[:3,:3].T+matrix[:3,3]);continue
            out=np.zeros_like(p);palette=palettes[mesh['skin']]
            for k in range(mesh['weights'].shape[1]):
                w=mesh['weights'][:,k];m=palette[mesh['joints'][:,k]];out+=(np.einsum('nij,nj->ni',m[:,:3,:3],p)+m[:,:3,3])*w[:,None]
            result.append(out)
        return result

def region(name):
    side=name[-1] if name.endswith(('.L','.R')) else ''
    if name.startswith(('finger','metacarpal','wrist')):return 'hand.'+side
    if name.startswith(('upperarm','lowerarm','shoulder','clavicle')):return 'arm.'+side
    if name.startswith(('toe','foot')):return 'foot.'+side
    if name.startswith(('upperleg','lowerleg')):return 'leg.'+side
    if name.startswith(('spine','pelvis','root')):return 'torso/pelvis'
    return 'head/face_or_other_source_joint'

def triangle_regions(mesh):
    if mesh['skin'] is None:return ['rigid_object:'+mesh['name']]*len(mesh['triangles'])
    rows=[]
    for tri in mesh['triangles']:
        scores=collections.defaultdict(float)
        for v in tri:
            for j,w in zip(mesh['joints'][v],mesh['weights'][v]):
                if w:scores[region(mesh['bone_names'][j])]+=float(w)/3
        rows.append(max(scores,key=scores.get))
    return rows

def audit_pair(a,b,pa,pb,tree_a,tree_b,self_pair,eps,witness_limit):
    ta,tb=a['triangles'],b['triangles'];candidates=tree_a.overlap(tree_b);counts=collections.Counter();confirmed=[];witnesses=[];regions=collections.Counter();adjacent_vertices=0
    for ia,ib in candidates:
        if self_pair and ia>=ib:continue
        counts['bvh_candidate_pairs']+=1
        if self_pair:
            shared=len(set(a['equivalence'][ta[ia]])&set(b['equivalence'][tb[ib]]))
            if shared>=2:counts['shared_source_edge_or_duplicate_face_excluded']+=1;continue
            if shared==1:adjacent_vertices+=1
        tri_a=pa[ta[ia]];tri_b=pb[tb[ib]];r=triangle_relation(tri_a,tri_b,eps);counts[r['kind']]+=1
        if r['kind']=='TRANSVERSE_INTERIOR_CROSSING':
            confirmed.append([int(ia),int(ib),r['segment_length_m']]);regions[a['regions'][ia]+' / '+b['regions'][ib]]+=1
            record={'triangle_indices':[int(ia),int(ib)],'source_vertex_indices':[ta[ia].tolist(),tb[ib].tolist()],'source_regions':[a['regions'][ia],b['regions'][ib]],'world_triangles_m':[tri_a.tolist(),tri_b.tolist()],**r};witnesses.append(record)
        elif r['kind']=='COPLANAR_OVERLAP_HOLD':
            counts['coplanar_overlap_area_sum_square_micrometres']+=round(r['projected_overlap_area_m2']*1e12)
    witnesses=sorted(witnesses,key=lambda r:r['segment_length_m'],reverse=True)[:witness_limit]
    pair_kind='SELF' if self_pair else 'BODY_OBJECT' if a['skin'] is None or b['skin'] is None else 'INTER_PARTICIPANT'
    return {'actors':[a['skin'],b['skin']],'mesh_nodes':[a['node'],b['node']],'mesh_names':[a.get('name'),b.get('name')],'kind':pair_kind,'counts':dict(counts),'shared_vertex_pairs_examined_not_blanket_excluded':adjacent_vertices,'proper_crossing_triangle_pairs':confirmed,'source_region_crossing_counts':dict(regions),'largest_crossing_witnesses':witnesses,'status':'TRANSVERSE_CROSSINGS_DETECTED' if confirmed else 'NO_TRANSVERSE_CROSSINGS_DETECTED_AT_THIS_SAMPLE; NOT_CONTACT_ACCEPTANCE'}

def method_controls():
    a=np.array([[-1,-1,0],[1,-1,0],[0,1,0]],float);b=np.array([[0,-.5,-1],[0,-.5,1],[0,.5,0]],float)
    crossing=triangle_relation(a,b);assert crossing['kind']=='TRANSVERSE_INTERIOR_CROSSING' and abs(crossing['segment_length_m']-1)<1e-12
    assert triangle_relation(a,b+[0,3,0])['kind'] in ('DISJOINT_PLANES','DISJOINT_INTERVALS')
    assert triangle_relation(a,b+[0,0,1])['kind']!='TRANSVERSE_INTERIOR_CROSSING'
    assert triangle_relation(a,a+[.1,0,0])['kind']=='COPLANAR_OVERLAP_HOLD'
    assert triangle_relation(a,np.zeros((3,3)))['kind']=='DEGENERATE_TRIANGLE_HOLD'
    # Shared point can coexist with an interior crossing; do not reject all
    # vertex-adjacent pairs. Normal shared-edge triangles are not crossings.
    vertex=np.array([[-1,-1,0],[.5,0,1],[.5,0,-1]],float);assert triangle_relation(a,vertex)['kind']=='TRANSVERSE_INTERIOR_CROSSING'
    adjacent=np.array([[-1,-1,0],[1,-1,0],[0,-2,1]],float);assert triangle_relation(a,adjacent)['kind']!='TRANSVERSE_INTERIOR_CROSSING'
    return {'proper_crossing_segment_1m':True,'separated_triangles_rejected':True,'point_touch_not_penetration':True,'coplanar_overlap_separate':True,'degenerate_triangle_held':True,'vertex_adjacent_interior_crossing_retained':True,'ordinary_shared_edge_not_penetration':True}

def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--model',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);ap.add_argument('--clip',action='append');ap.add_argument('--fractions',type=float,nargs='+',default=[0,.125,.25,.375,.5,.625,.75,.875,1]);ap.add_argument('--times',type=float,nargs='+');ap.add_argument('--epsilon-m',type=float,default=EPSILON_M);ap.add_argument('--witness-limit',type=int,default=12);ap.add_argument('--dump-replay',type=Path);ap.add_argument('--include-rigid-props',action='store_true');args=ap.parse_args(argv)
    assert BVHTree is not None,'Use Blender Python for the BVH broad phase';assert 0<args.epsilon_m<=1e-4 and args.witness_limit>0;started=time.time();model=GLB(args.model,include_rigid_props=args.include_rigid_props)
    for mesh in model.meshes:mesh['regions']=triangle_regions(mesh)
    report={'schema':'oneirifact.actual-surface-crossing-audit/v1','model_sha256':sha(model.raw),'model_bytes':len(model.raw),'source_code_sha256':sha(Path(__file__).read_bytes()),'method_controls':method_controls(),'numerical_tolerance_m':args.epsilon_m,'samples':[],'scope':'Original exterior triangle surfaces, actual complete source GLB LBS; no anatomy overlay, cloth or organ contact included.','method':{'broad_phase':'Blender BVHTree overlap candidates; never accepted directly as penetration','narrow_phase':'Independent triangle-plane signed distances and overlap intervals on the plane-intersection line; strict two-plane interior straddling and positive segment length required.','self_adjacency':'Same source face and pairs sharing an original source edge are excluded; exact coincident source vertices count as equivalent only with an identical full source skin field. Pairs sharing only one vertex remain tested for crossings away from that vertex.','coplanar':'Separate projected polygon-overlap category, not transverse penetration.','replay':'Quaternion SLERP and all12 packed influence slots/all9 positive source weights; original node hierarchy and inverse binds.','regions':'Dominant source rig influence region, not anatomical tissue identity.','reference':'https://fileadmin.cs.lth.se/cs/Personal/Tomas_Akenine-Moller/code/tritri_tam.pdf'},'limits':['No penetration depth, collision force, friction, support, grip or stable contact acceptance.','A contained body with no surface crossings can evade this test; robust closed-volume containment is not qualified.','Coplanar and within-tolerance surface overlap remain explicit unresolved categories.','Excluded shared-edge adjacency can hide local fold-over/coplanar overlap; no full manifold or local inversion acceptance.','Sampling does not establish continuous-time separation between samples.','Intentional contact never exempts a confirmed transverse crossing.'],'meshes':[{'node':m['node'],'skin':m['skin'],'name':m['name'],'kind':m['kind'],'vertices':len(m['position']),'triangles':len(m['triangles']),'source_positions_sha256':sha(m['position'].tobytes()),'source_triangles_sha256':sha(m['triangles'].tobytes()),'source_weight_sets':3 if m['skin'] is not None else 0,'maximum_positive_influences':int((m['weights']>0).sum(1).max())} for m in model.meshes]}
    report['rigid_props_included']=bool(args.include_rigid_props)
    report['rigid_prop_scope']='Actual rigid GLB triangles and complete animated node hierarchy, body/object pairs only; no object/object or rigid self audit.' if args.include_rigid_props else 'EXCLUDED; opt in with --include-rigid-props'
    # Compare each actor with its own source-rest surface. Source-rest actors
    # may occupy the same origin, so inter-participant rest overlap is omitted.
    rest_positions=model.pose(None,0.)
    rest_crossings={}
    report['source_rest_self_baselines']=[]
    for i,mesh in enumerate(model.meshes):
        if mesh['skin'] is None:continue
        p=rest_positions[i]
        tree=BVHTree.FromPolygons(p.tolist(),mesh['triangles'].tolist(),all_triangles=True,epsilon=args.epsilon_m)
        baseline=audit_pair(mesh,mesh,p,p,tree,tree,True,args.epsilon_m,args.witness_limit)
        baseline['sample_semantics']='Original source node transforms without animation; self only. Not activity time zero.'
        rest_crossings[i]={(a,b) for a,b,_ in baseline['proper_crossing_triangle_pairs']}
        report['source_rest_self_baselines'].append(baseline)
    for receipt in report['meshes']:
        receipt['source_positions_hash_encoding']='Decoded POSITION accessor as little-endian float64, C-order Nx3; GLB hash pins original bytes.'
        receipt['source_triangles_hash_encoding']='Decoded original triangle indices as little-endian int32, C-order Nx3.'
    for clip in args.clip or model.animations:
        duration=model.duration(clip);times=args.times if args.times is not None else [float(f*duration) for f in args.fractions]
        for t in times:
            assert 0<=t<=duration;posed=model.pose(clip,t);trees=[BVHTree.FromPolygons(p.tolist(),m['triangles'].tolist(),all_triangles=True,epsilon=args.epsilon_m) for p,m in zip(posed,model.meshes)]
            sample={'clip':clip,'time_s':t,'duration_s':duration,'native_frame_at_24fps':1+24*t,'pairs':[]}
            for i,a in enumerate(model.meshes):
                for j in range(i,len(model.meshes)):
                    b=model.meshes[j]
                    if a['skin'] is None and b['skin'] is None:continue
                    pair=audit_pair(a,b,posed[i],posed[j],trees[i],trees[j],i==j,args.epsilon_m,args.witness_limit)
                    if i==j:
                        current={(a,b) for a,b,_ in pair['proper_crossing_triangle_pairs']}
                        baseline=rest_crossings[i]
                        pair['source_rest_comparison']={
                            'source_rest_crossing_pairs':len(baseline),
                            'also_crossing_at_source_rest':len(current&baseline),
                            'absent_from_source_rest_crossing_pairs':len(current-baseline),
                            'source_rest_crossing_pairs_absent_at_sample':len(baseline-current),
                            'semantics':'Triangle-pair correspondence to the source-rest test; neither category is excluded from the reported crossing count.',
                        }
                        for witness in pair['largest_crossing_witnesses']:
                            witness['also_crossing_at_source_rest']=tuple(witness['triangle_indices']) in baseline
                    sample['pairs'].append(pair)
            report['samples'].append(sample);print('R260_CROSSING_SAMPLE',json.dumps({'clip':clip,'time_s':t,'counts':[{'kind':p['kind'],'actors':p['actors'],'crossings':p['counts'].get('TRANSVERSE_INTERIOR_CROSSING',0)} for p in sample['pairs']]}),flush=True)
    if args.dump_replay:
        args.dump_replay.mkdir(parents=True,exist_ok=True);probe=report['samples'][0];positions=model.pose(probe['clip'],probe['time_s']);meta={'clip':probe['clip'],'time_s':probe['time_s'],'model_sha256':sha(model.raw),'included_rigid_props':args.include_rigid_props,'meshes':[]}
        for i,p in enumerate(positions):
            filename=f'mesh-{i}.f64';data=p.astype('<f8').tobytes();(args.dump_replay/filename).write_bytes(data);meta['meshes'].append({'node':model.meshes[i]['node'],'primitive':model.meshes[i]['primitive'],'kind':model.meshes[i]['kind'],'vertices':len(p),'file':filename,'sha256':sha(data)})
        (args.dump_replay/'metadata.json').write_text(json.dumps(meta,indent=2)+'\n')
    report['summary']={'samples':len(report['samples']),'proper_crossing_pairs':sum(p['counts'].get('TRANSVERSE_INTERIOR_CROSSING',0) for s in report['samples'] for p in s['pairs']),'self_crossing_pairs':sum(p['counts'].get('TRANSVERSE_INTERIOR_CROSSING',0) for s in report['samples'] for p in s['pairs'] if p['kind']=='SELF'),'inter_participant_crossing_pairs':sum(p['counts'].get('TRANSVERSE_INTERIOR_CROSSING',0) for s in report['samples'] for p in s['pairs'] if p['kind']=='INTER_PARTICIPANT'),'body_object_crossing_pairs':sum(p['counts'].get('TRANSVERSE_INTERIOR_CROSSING',0) for s in report['samples'] for p in s['pairs'] if p['kind']=='BODY_OBJECT'),'elapsed_s':time.time()-started};report['status']='TRANSVERSE_CROSSINGS_DETECTED' if report['summary']['proper_crossing_pairs'] else 'NO_TRANSVERSE_CROSSINGS_AT_SAMPLES; CONTACT_REMAINS_UNQUALIFIED';args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');print('R260_CROSSING_SUMMARY',json.dumps(report['summary']),flush=True)
    return report
if __name__=='__main__':main(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else None)
