"""Independent, standard-library case-level factorial analyzer."""
import argparse, csv, hashlib, itertools, json, math, pathlib, sys

def require(c, message):
    if not c:
        raise ValueError(message)

def read(base,n):
    with (base/(n+'.tsv')).open() as f:
        return list(csv.DictReader(f,delimiter='\t'))

def mean(xs):
    return sum(xs)/len(xs)

def product(xs):
    return math.prod(xs)

def finite(x):
    y=float(x); require(math.isfinite(y),'nonfinite observation'); return y

def close(a,b,tol=1e-8):
    return abs(float(a)-float(b))<=tol*max(1.,abs(float(a)),abs(float(b)))

def group(rows,key):
    out={}
    for x in rows: out.setdefault(x[key],[]).append(x)
    return out

def validate_design(spec):
    rows=spec['rows']; fs=spec['factors']
    require(len(fs)==3 and len(rows)==12 and len({r['id'] for r in rows})==12,'invalid design dimensions')
    require([r['order'] for r in rows]==list(range(12)),'run order')
    corners=[r for r in rows if r['role']=='corner']
    require({tuple(r['codes']) for r in corners}==set(itertools.product((-1,1),repeat=3)) and len(corners)==8,'incomplete corners')
    idx={r['id']:r for r in rows}
    repeats=[r for r in rows if r['role']=='repeat']
    require(len(repeats)==2 and {tuple(r['codes']) for r in repeats}=={(-1,-1,-1),(1,1,1)},'repeat corners')
    require(all(idx[r['reference']]['role']=='corner' and r['codes']==idx[r['reference']]['codes'] for r in repeats),'repeat references')
    centers=[r for r in rows if r['role']=='center']
    require(len(centers)==2 and all(r['codes']==[0,0,0] for r in centers),'center replicates')
    for r in rows:
        require(len(r['values'])==3 and all(close(v,(f['low']+f['high'])/2+c*(f['high']-f['low'])/2) for v,c,f in zip(r['values'],r['codes'],fs)),'factor coding')
    return idx

def contrast(spec,responses):
    idx=validate_design(spec)
    corners=[r for r in spec['rows'] if r['role']=='corner']
    if any(r['id'] not in responses for r in corners):
        return {'status':'HELD_MISSING_OR_FAILED_CORNERS','missing':[r['id'] for r in corners if r['id'] not in responses]}
    rep=[r for r in spec['rows'] if r['role']=='repeat']
    cen=[r for r in spec['rows'] if r['role']=='center']
    names=[f['name'] for f in spec['factors']]
    vals=[finite(responses[r['id']]) for r in corners]
    effects={}
    for n in range(1,4):
        for axes in itertools.combinations(range(3),n):
            effects['*'.join(names[i] for i in axes)]=sum(product(r['codes'][i] for i in axes)*y for r,y in zip(corners,vals))/4.
    all_controls=all(r['id'] in responses for r in rep+cen)
    if not all_controls:
        return {'status':'HELD_REPEAT_OR_CENTER_MISSING','unqualified_contrasts':effects}
    repeat_deltas={r['id']:abs(finite(responses[r['id']])-finite(responses[r['reference']])) for r in rep}
    repeat_deltas['center_pair']=abs(finite(responses[cen[0]['id']])-finite(responses[cen[1]['id']]))
    floor=max(1e-8,3*max(repeat_deltas.values()))
    curvature=mean([finite(responses[r['id']]) for r in cen])-mean(vals)
    return {'status':'DESCRIPTIVE_SCREEN','mean_corner_response':mean(vals),'corner_range':max(vals)-min(vals),'effects':effects,'effect_order':sorted(effects,key=lambda x:(-abs(effects[x]),x)),'repeat_deltas':repeat_deltas,'resolution_floor':floor,'above_repeat_floor':[k for k in effects if abs(effects[k])>floor],'center_minus_corner_mean':curvature,'curvature_above_repeat_floor':abs(curvature)>floor}

def selftest(spec):
    idx=validate_design(spec)
    coeff=[2.,-3.,5.,7.,-11.,13.,17.]
    def oracle(row):
        a,b,c=row['codes']
        return 101+sum(x*y for x,y in zip(coeff,(a,b,c,a*b,a*c,b*c,a*b*c)))+(4. if row['role']=='center' else 0.)
    vals={k:oracle(r) for k,r in idx.items()}
    out=contrast(spec,vals)
    expected=[2*c for c in coeff]
    require(out['status']=='DESCRIPTIVE_SCREEN' and all(close(a,b) for a,b in zip(out['effects'].values(),expected)) and len(out['effects'])==7,'analytic contrast control')
    require(close(out['center_minus_corner_mean'],4.) and max(out['repeat_deltas'].values())==0,'curvature/repeat controls')
    bad=vals.copy(); del bad['corner_0']
    require(contrast(spec,bad)['status']=='HELD_MISSING_OR_FAILED_CORNERS','missing corner negative')
    bad=vals.copy();del bad['center_1']
    require(contrast(spec,bad)['status']=='HELD_REPEAT_OR_CENTER_MISSING','missing control negative')
    mutated=json.loads(json.dumps(spec));mutated['rows'][0]['values'][0]+=1.
    try: validate_design(mutated)
    except ValueError: pass
    else: raise ValueError('factor mutation accepted')
    print('DOE_ANALYTIC_CONTROLS PASS')

def audit(spec,base):
    idx=validate_design(spec)
    cases,els,ls,motion,ctrl=map(lambda n:read(base,n),('cases','elements','layers','motion','controls'))
    require([x['case'] for x in cases]==[r['id'] for r in spec['rows']],'case order/completeness')
    require(len({x['integrator'] for x in cases})==1,'integrator drift')
    allrows=[group(x,'case') for x in (els,ls,motion,ctrl)]
    require(all(set(g)==set(idx) for g in allrows),'unexpected or missing case rows')
    out=[];responses={}
    regions={'deep','middle','superficial','face','tongue'}
    for c in cases:
        k=c['case'];trial=idx[k];e,l,m,u=[g[k] for g in allrows]
        values=dict(zip([f['name'] for f in spec['factors']],trial['values']))
        settings={n:values.get(n,1. if n.endswith('_scale') else 0.) for n in ('deep_scale','superficial_scale','ZYG','OOM','GGP_L')}
        require(int(c['order'])==trial['order'] and c['role']==trial['role'],'case factor identity')
        require(all(close(c[n],v) for n,v in settings.items()),'actual factor drift')
        require(close(c['max_step_s'],.0005) and tuple(int(c[n]) for n in ('inner_nodes','outer_nodes','shared_nodes'))==(2180,2180,0),'clock or source layers')
        require(len(l)==3 and {x['region'] for x in l}==regions-{'face','tongue'},'layer coverage')
        for x in l:
            scale=settings.get(x['region']+'_scale',1.)
            require(int(x['elements'])==2114 and int(x['unique_nodes'])>0 and close(x['expected_scale'],scale),'layer count/scale')
            for n in ('c10','c20'):
                require(finite(x[n+'_base'])>0 and all(close(x[n+'_'+s],float(x[n+'_base'])*scale) for s in ('min','max')),'actual material field')
            require(close(x['bulk_base'],x['bulk_actual']),'bulk drift')
        frames=sorted({int(x['frame']) for x in e})
        require(frames==list(range(len(frames))) and frames and len(frames)<=5,'sample frame sequence')
        require(len(e)==3*len(frames) and len(m)==5*len(frames) and len(u)==3*len(frames),'sample cardinality')
        require(len({(x['frame'],x['path'],x['element_class']) for x in e})==len(e),'duplicate integration groups')
        require(len({(x['frame'],x['region']) for x in m})==len(m) and len({(x['frame'],x['bundle']) for x in u})==len(u),'duplicate motion/control')
        for f in frames:
            a=[x for x in e if int(x['frame'])==f]; b=[x for x in m if int(x['frame'])==f]; d=[x for x in u if int(x['frame'])==f]
            require(sum(int(x['elements']) for x in a)==7082 and sum(int(x['integration_points']) for x in a)==56020,'native integration count')
            require(all(0<=finite(x['max_relative_native_det_error'])<1e-6 for x in a),'determinant cross-check')
            require({x['region'] for x in b}==regions and {x['bundle'] for x in d}=={'ZYG','OOM','GGP_L'},'sample identity')
            require(all(close(x['time_s'],f*.01) for x in a+b+d),'sample time')
            require(all(0<=finite(x['rms_displacement_native'])<=finite(x['max_displacement_native'])+1e-8 for x in b),'motion bounds')
            for x in d:
                v=settings[x['bundle']] if f<=3 else 0.
                require(close(x['command'],v) and close(x['primary_excitation'],v,1e-7),'activation control')
                finite(x['net_excitation'])
        mn=min(finite(x['min_detF']) for x in e);bad=sum(int(x['nonpositive_points']) for x in e)
        require(close(mn,c['min_detF']) and bad==int(c['nonpositive_points']),'determinant receipt')
        ok=c['status']=='POSITIVE_SAMPLED_COMPLETED'
        require(c['status'] in ('POSITIVE_SAMPLED_COMPLETED','HELD_SOLVER_STOPPED','HELD_NONPOSITIVE_DETERMINANT'),'unknown status')
        if ok:
            require(frames==list(range(5)) and close(c['last_time_s'],.04) and bad==0 and mn>0,'complete case gate')
            v={x['region']+'_rms_at_30ms_native':finite(x['rms_displacement_native']) for x in m if int(x['frame'])==3}
            v['face_rms_at_40ms_native']=next(finite(x['rms_displacement_native']) for x in m if x['region']=='face' and int(x['frame'])==4)
            v['min_detF']=mn
            responses[k]=v
        out.append({**c,'frames':len(frames),'integration_observations':sum(int(x['integration_points']) for x in e),'responses':responses.get(k)})
    keys=('face_rms_at_30ms_native','tongue_rms_at_30ms_native','deep_rms_at_30ms_native','middle_rms_at_30ms_native','superficial_rms_at_30ms_native','face_rms_at_40ms_native','min_detF')
    contrasts={key:contrast(spec,{k:v[key] for k,v in responses.items()}) for key in keys}
    return {'cases':out,'contrasts':contrasts,'complete_trials':len(responses),'sampled_integration_observations':sum(c['integration_observations'] for c in out),'status':'DESCRIPTIVE_SCREEN' if all(x['status']=='DESCRIPTIVE_SCREEN' for x in contrasts.values()) else 'HELD'}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--design',required=True,choices=('material','activation'))
    p.add_argument('--manifest',type=pathlib.Path,required=True)
    p.add_argument('--evidence',type=pathlib.Path)
    p.add_argument('--selftest',action='store_true')
    a=p.parse_args()
    raw=a.manifest.read_bytes();doc=json.loads(raw);spec=doc['designs'][a.design]
    selftest(spec)
    if a.selftest:return
    require(a.evidence is not None,'missing evidence path')
    report=audit(spec,a.evidence/'BadinJawTongueFaceDemo')
    report.update({'design':a.design,'manifest_sha256':hashlib.sha256(raw).hexdigest(),'limitations':['Single deterministic donor, one host per complete design; repeat errors are numerical/reload repeatability, not independent human samples.','Raw displacements from own initial state include passive drift; factorial contrasts are changes in scalar response, not vector superposition.','Layer adjacency is geometric, not histology. Fixed authored solver and .5ms max step do not establish numerical convergence.','No physiological calibration or public production acceptance. No p-values or pseudoreplicated samples.']})
    (a.evidence/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
    print('CRANIOFACIAL_DOE_AUDIT '+json.dumps(report,sort_keys=True))
if __name__=='__main__':main()
