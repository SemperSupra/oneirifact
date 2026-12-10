"""Independent case-level lip collider factorial diagnostic; no missing-data imputation."""
import csv,json,math,pathlib,sys,hashlib
def req(v,m):
    if not v:raise ValueError(m)
def f(x):
    y=float(x);req(math.isfinite(y),'nonfinite observation');return y
def close(a,b,t=1e-7):
    return abs(float(a)-float(b))<=t*max(1.,abs(float(a)),abs(float(b)))
def effect(v):
    a,b,c,d=(v[k] for k in ('tri_rest','tri_active','contour_rest','contour_active'))
    return {'collider':(c+d-a-b)/2,'activation':(b+d-a-c)/2,'collider*activation':(a+d-b-c)/2}
req(effect(dict(tri_rest=1,tri_active=3,contour_rest=5,contour_active=11))==dict(collider=6,activation=4,**{'collider*activation':2}),'contrast oracle')
base=pathlib.Path(sys.argv[1]);raw=(base/'design.json').read_bytes();doc=json.loads(raw)
trials=doc['trials'];req(len(trials)==8 and [r['order'] for r in trials]==list(range(8)),'frozen design')
p=base/'BadinJawTongueFaceDemo'
def read(n):
    with (p/(n+'.tsv')).open() as x:return list(csv.DictReader(x,delimiter='\t'))
cases,rows,contact=map(read,('cases','elements','contact'))
req([x['case'] for x in cases]==[x['id'] for x in trials],'case inventory/order')
req(len({x['method'] for x in cases})==len({x['source_collider'] for x in cases})==1,'authored contact method/source drift')
req(set(x['case'] for x in rows)==set(x['case'] for x in contact)==set(x['case'] for x in cases),'extra/missing samples')
summary=[];results={};mesh=None
for c,d in zip(cases,trials):
    k=c['case'];q=[x for x in rows if x['case']==k];r=[x for x in contact if x['case']==k]
    req(c['role']==d['role'] and int(c['order'])==d['order'] and c['collider']==d['collider'] and close(c['command'],d['command']) and int(c['enabled'])==int(d['enabled']),'factor readback')
    topo=tuple(int(c[x]) for x in ('upper_vertices','lower_vertices','upper_faces','lower_faces','upper_closed','lower_closed','upper_manifold','lower_manifold'))
    req(topo[:4]==(258,274,448,479) and all(x in (0,1) for x in topo[4:]),'mesh census')
    if mesh is None:mesh=topo
    req(topo==mesh,'mesh drift')
    frames=sorted({int(x['frame']) for x in q})
    req(frames==list(range(len(frames))) and frames and len(q)==3*len(frames) and len(r)==len(frames) and sorted(int(x['frame']) for x in r)==frames,'sample inventory')
    req(len({(x['frame'],x['path'],x['element_class']) for x in q})==len(q),'duplicate element groups')
    for frame in frames:
        z=[x for x in q if int(x['frame'])==frame]
        req(sum(int(x['elements']) for x in z)==7082 and sum(int(x['integration_points']) for x in z)==56020,'quadrature count')
        req(all(close(x['time_s'],frame*.01) and 0<=f(x['max_relative_native_det_error'])<1e-6 for x in z),'quadrature time/error')
    minimum=min(f(x['min_detF']) for x in q);bad=sum(int(x['nonpositive_points']) for x in q)
    req(close(c['min_detF'],minimum) and int(c['nonpositive_points'])==bad,'determinant receipt')
    complete=c['status']=='POSITIVE_SAMPLED_COMPLETED'
    req(c['status'] in ('POSITIVE_SAMPLED_COMPLETED','HELD_SOLVER_STOPPED','HELD_NONPOSITIVE_DETERMINANT'),'status')
    if complete:req(frames==list(range(5)) and bad==0 and minimum>0 and close(c['last_time_s'],.04),'completion')
    for x in r:
        frame=int(x['frame']);h=int(x['handler_count']);info=int(x['info_present'])
        req(h in (0,1) and info in (0,1) and info<=h and int(x['pair_identity_verified'])==1,'pair/info identity')
        req(x['collider']==c['collider'] and x['method']==c['method'] and x['enabled']==c['enabled'] and close(x['time_s'],frame*.01),'contact factor/time drift')
        expected=d['command'] if frame<=3 else 0.
        req(close(x['command'],expected) and close(x['primary_excitation'],expected),'activation drift')
        req(int(x['in_contact']) in (0,1) and int(x['contact_records'])>=0,'contact census')
        for i in (0,1):
            area=f(x[f'area{i}_native2']);status=x[f'area{i}_status']
            req((status=='NO_HANDLER' and h==0 and area==0) or (status=='UNAVAILABLE' and h==1 and area==-1) or (status=='MEASURED' and h==1 and area>=0),'area status')
            req(int(x[f'force_map{i}'])>=0 and f(x[f'sum_force_norm{i}_native'])>=0,'force range')
        for field in ('triangle_intersections','contours','upper_regions','lower_regions','upper_penetrating_points','lower_penetrating_points'):
            n=int(x[field]);req(n>=-1 and (info or n==-1),'geometry availability')
        for side in ('upper','lower'):
            n=int(x[side+'_penetrating_points']);depth=f(x[side+'_max_depth_native'])
            req((n==-1 and depth==-1) or (n>=0 and depth>=0 and (n!=0 or depth==0)),'depth availability')
        if not h:req(all(int(x[t])==0 for t in ('in_contact','contact_records','force_map0','force_map1')),'no handler invariant')
    measures={'detected_samples':sum(int(x['in_contact']) for x in r),'peak_contact_records':max(int(x['contact_records']) for x in r),'peak_force_norm_native':max(max(f(x['sum_force_norm0_native']),f(x['sum_force_norm1_native'])) for x in r),'min_detF':minimum,'area_measured_samples':sum(int(x['info_present']) and any(x[f'area{i}_status']=='MEASURED' for i in (0,1)) for x in r)}
    if complete:results[k]=measures
    summary.append({**c,'frames':len(frames),'integration_observations':sum(int(x['integration_points']) for x in q),'responses':measures,'contact_samples':r})
corners=[x['id'] for x in trials if x['role']=='corner'];reps=[x for x in trials if x['role']=='repeat']
neg=[x['id'] for x in trials if x['role']=='negative']
neg_ok=all(k in results and results[k]['detected_samples']==results[k]['peak_contact_records']==results[k]['peak_force_norm_native']==0 for k in neg)
full=all(k in results for k in corners) and all(x['id'] in results and x['reference'] in results for x in reps)
contrasts={}
if full and neg_ok:
    for m in doc['analysis']['primary']:
        v={k:results[k][m] for k in corners};delta={x['id']:abs(results[x['id']][m]-results[x['reference']][m]) for x in reps};floor=max(1e-8,3*max(delta.values()))
        e=effect(v);contrasts[m]={'effects':e,'repeat_differences':delta,'resolution_floor':floor,'above_repeat_floor':[k for k in e if abs(e[k])>floor]}
report={'scope':'ACTUAL_DONOR_LIP_COLLIDER_ACTIVATION_2X2_DIAGNOSTIC','design_sha256':hashlib.sha256(raw).hexdigest(),'status':'DESCRIPTIVE_SCREEN' if full and neg_ok else 'HELD','disabled_controls_pass':neg_ok,'cases':summary,'contrasts':contrasts,'limitations':['Same source contact method and solver, in-memory collider selection only. Native penetration/area/force records are algorithm-dependent. No handler or unavailable measurements do not establish geometric clearance. Open/nonmanifold mesh status must remain explicit.','No independent geometric oracle, physiological closure, continuous positivity or production acceptance. No raw geometry exported.']}
(base/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
print('LIP_COLLIDER_DOE_AUDIT '+json.dumps(report,sort_keys=True))
