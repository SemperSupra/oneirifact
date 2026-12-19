"""Independent, standard-library verification and preregistered interpolation."""
import csv,json,math,os,pathlib,hashlib
BASE=pathlib.Path('response-evidence')
P=BASE/'BadinJawTongueFaceDemo'
MODE=os.environ['ONEIRIFACT_RESPONSE_MODE']
BLOCK=os.environ['ONEIRIFACT_RESPONSE_BLOCK']
spec=json.loads((BASE/'design.json').read_text())
assert spec['mode']==MODE and BLOCK in spec['blocks']
def read(n):
    with (P/(n+'.tsv')).open() as f:return list(csv.DictReader(f,delimiter='\t'))
def finite(x):
    y=float(x);assert math.isfinite(y);return y
def close(a,b,tol=1e-8):
    return abs(float(a)-float(b))<=tol*max(1.,abs(float(a)),abs(float(b)))
def lagrange(points,x):
    return sum(y*math.prod((x-a)/(b-a) for a,_ in points if a!=b) for b,y in points)
assert close(lagrange([(0.,1.),(.5,2.25),(1.,4.)],.25),1.5625)
cases,elems,layers,motion,ctrl=map(read,['cases','elements','layers','motion','controls'])
trials=spec['ordered_trials']
assert [c['case'] for c in cases]==['case_%02d'%i for i in range(len(trials))]
assert len(cases)==len(trials)
responses={};summ=[];rnames={'deep','middle','superficial','face','tongue'}
for i,c in enumerate(cases):
    k=c['case']; scale,act=trials[i]
    assert int(c['order'])==i and close(c['deep_scale'],scale) and close(c['activation'],act)
    assert close(c['step'],spec['max_step_s']) and c['integrator']==('Trapezoidal' if BLOCK=='trapezoidal' else 'ConstrainedBackwardEuler')
    e,l,m,u=[[v for v in rows if v['case']==k] for rows in (elems,layers,motion,ctrl)]
    assert len(l)==3 and {v['region'] for v in l}=={'deep','middle','superficial'}
    for v in l:
        expected=scale if v['region']=='deep' else 1.
        assert int(v['elements'])==2114 and int(v['nodes'])>0 and close(v['scale'],expected)
        for n in ('c10','c20'):
            assert finite(v[n+'_base'])>0 and all(close(v[n+'_'+s],float(v[n+'_base'])*expected) for s in ('min','max'))
        assert close(v['bulk_base'],v['bulk_actual'])
    frames=sorted({int(v['frame']) for v in e});assert frames==list(range(len(frames))) and frames and len(frames)<=5
    assert len(e)==3*len(frames) and len(m)==5*len(frames) and len(u)==3*len(frames)
    assert len({(v['frame'],v['path'],v['element_class']) for v in e})==len(e)
    assert len({(v['frame'],v['region']) for v in m})==len(m)
    assert len({(v['frame'],v['bundle']) for v in u})==len(u)
    for f in frames:
        z=[v for v in e if int(v['frame'])==f];a=[v for v in m if int(v['frame'])==f];b=[v for v in u if int(v['frame'])==f]
        assert sum(int(v['elements']) for v in z)==7082 and sum(int(v['integration_points']) for v in z)==56020
        assert all(0<=finite(v['max_relative_native_det_error'])<1e-6 for v in z)
        assert {v['region'] for v in a}==rnames and {v['bundle'] for v in b}=={'ZYG','OOM','GGP_L'}
        assert all(close(v['time_s'],f*.01) for v in z+a+b)
        for v in a:
            assert finite(v['rms_from_initial'])>=0
            r,q=finite(v['rms_vs_paired_rest']),finite(v['max_vs_paired_rest'])
            assert (r==q==-1) or 0<=r<=q+1e-8
            if act==0.:assert r==q==0
        for v in b:
            cmd=act if v['bundle']==spec['target'] and f<=3 else 0.
            assert close(v['command'],cmd) and close(v['primary_excitation'],cmd,1e-7)
            finite(v['net_excitation'])
    mn=min(finite(v['min_detF']) for v in e);bad=sum(int(v['nonpositive_points']) for v in e)
    assert close(mn,c['min_detF']) and bad==int(c['nonpositive_points'])
    assert c['status'] in ('POSITIVE_SAMPLED_COMPLETED','HELD_SOLVER_STOPPED','HELD_NONPOSITIVE_DETERMINANT')
    if c['status']=='POSITIVE_SAMPLED_COMPLETED':
        assert frames==list(range(5)) and close(c['last_time_s'],.04) and bad==0 and mn>0
        if all(finite(v['rms_vs_paired_rest'])>=0 for v in m):
            responses[(scale,act)]={**{v['region']+'_rms_'+v['frame']:finite(v['rms_vs_paired_rest']) for v in m if int(v['frame']) in (3,4)},'min_detF':mn}
    summ.append({**c,'frames':len(frames),'observations':56020*len(frames),'responses':responses.get((scale,act))})
complete=len(responses)==len(trials)
if complete:
    if MODE=='deep':
        cells={s:responses[(s,.1)] for s in spec['levels']}
    else:cells={a:responses[(1.,a)] for a in spec['levels']}
    report={}
    for metric in sorted(cells[spec['levels'][0]]):
        anchors=[(x,cells[x][metric]) for x in spec['anchors']]
        line=[anchors[0],anchors[-1]]
        held=[]
        for x in spec['heldout']:
            y=cells[x][metric];l=lagrange(line,x);q=lagrange(anchors,x)
            held.append({'level':x,'observed':y,'linear':l,'quadratic':q,'linear_abs_error':abs(l-y),'quadratic_abs_error':abs(q-y)})
        report[metric]={'anchor_values':anchors,'heldout':held,'observed_span':max(v[metric] for v in cells.values())-min(v[metric] for v in cells.values()),'linear_mae':sum(v['linear_abs_error'] for v in held)/len(held),'quadratic_mae':sum(v['quadratic_abs_error'] for v in held)/len(held)}
else:report={}
out={'scope':'ACTUAL_PAIRED_RESPONSE_SURFACE_HELDOUT_DIAGNOSTIC','mode':MODE,'block':BLOCK,'design_sha256':hashlib.sha256((BASE/'design.json').read_bytes()).hexdigest(),'status':'DESCRIPTIVE_HELDOUT_SCREEN' if complete else 'HELD_INCOMPLETE','complete_cases':len(responses),'cases':summ,'observations':sum(c['observations'] for c in summ),'interpolation':report,'limitations':['One donor, one host per solver block. Paired-rest vector RMS is not physiological realism.','Quadratic interpolation is a descriptive local approximation; no clinical parameters, no population inference, no production admission.','Unseen factor levels are held out from fit, not independent human subjects. Cross-solver comparisons require both blocks.']}
(BASE/'receipt.json').write_text(json.dumps(out,indent=2)+'\n')
print('RESPONSE_SURFACE_AUDIT '+json.dumps(out,sort_keys=True))
