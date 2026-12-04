"""Original synthetic gate/transport reference; not human swallowing biomechanics."""
import itertools, json, math, pathlib, sys
out=pathlib.Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
# Unitless conductance and normalized inventory; no clinical parameters.
def airflow(o,n,a,drive):
    # Two parallel exits, serial laryngeal gate.
    if not a or o+n==0:return (0.,0.,0.)
    q=drive/(1/a+1/(o+n))
    return q,q*o/(o+n),q*n/(o+n)
def flow_oracle(o,n,a,drive):
    p=a*drive/(a+o+n) if a+o+n else 0
    return a*(drive-p),o*p,n*p
air=[]
for o,n,a,drive in itertools.product((0,1),(0,1),(0,1),(-1.,1.)):
    q=airflow(o,n,a,drive);ref=flow_oracle(o,n,a,drive)
    assert max(abs(x-y) for x,y in zip(q,ref))<1e-12
    assert abs(q[0]-q[1]-q[2])<1e-12
    assert not (not a and any(q))
    air.append({'oral_gate':o,'nasal_gate':n,'airway_gate':a,'drive':drive,'flows':q})
# For a unit bolus in the common pharyngeal compartment, competing artificial
# exits to esophagus, airway, nasal space. First order toy transfer, not CFD.
def transport(g,k,dt):
    m=1.; bins=[0.,0.,0.]
    for _ in range(round(1/dt)):
        d=[m*k*dt*x for x in g]; m-=sum(d)
        for i,v in enumerate(d):bins[i]+=v
        assert m>=0 and all(x>=0 for x in bins)
        assert abs(m+sum(bins)-1)<1e-12
    return [m,*bins]
def reference(g,k):
    total=sum(g);m=math.exp(-k*total)
    return [m,*[(1-m)*x/total if total else 0 for x in g]]
def critique(q,g):
    flags=[]
    if any(x<0 for x in q):flags.append('NEGATIVE_INVENTORY')
    if abs(sum(q)-1)>1e-10:flags.append('MASS_DRIFT')
    if any(not gate and abs(x)>1e-10 for gate,x in zip(g,q[1:])):flags.append('CLOSED_GATE_LEAK')
    if q[2]>1e-10:flags.append('AIRWAY_ROUTE')
    if q[3]>1e-10:flags.append('NASAL_ROUTE')
    return flags
bolus=[]
for e,a,n,k in itertools.product((0,1),(0,1),(0,1),(.4,1.2)):
    g=(e,a,n);ref=reference(g,k);trials=[]
    for dt in (.05,.025,.0125):
        q=transport(g,k,dt)
        error=max(abs(x-y) for x,y in zip(q,ref))
        flags=critique(q,g)
        assert not any(x in flags for x in ('NEGATIVE_INVENTORY','MASS_DRIFT','CLOSED_GATE_LEAK'))
        assert ('AIRWAY_ROUTE' in flags)==bool(a)
        assert ('NASAL_ROUTE' in flags)==bool(n)
        trials.append({'dt':dt,'inventory':q,'max_error':error,'flags':flags})
    assert trials[2]['max_error']<=trials[1]['max_error']+1e-12<=trials[0]['max_error']+2e-12
    bolus.append({'gates':g,'rate':k,'reference':ref,'trials':trials})
# Solid token: fail closed on multiple permitted routes; identify explicit
# wrong-route gate without claiming likelihood or medical safety.
def solid(g):
    if sum(g)!=1:return 'HELD_AMBIGUOUS' if sum(g)>1 else 'HELD_CLOSED'
    return ('ESOPHAGUS','AIRWAY_FAULT','NASAL_FAULT')[g.index(1)]
solids=[{'gates':g,'status':solid(g)} for g in itertools.product((0,1),repeat=3)]
assert solid((1,0,0))=='ESOPHAGUS' and solid((1,1,0))=='HELD_AMBIGUOUS'
assert solid((0,1,0))=='AIRWAY_FAULT' and solid((0,0,0))=='HELD_CLOSED'
negative={'leak':critique([.5,.4,.1,0],(1,0,0)),'loss':critique([.5,.4,0,0],(1,0,0)),'negative':critique([1.1,-.1,0,0],(1,0,0))}
assert 'CLOSED_GATE_LEAK' in negative['leak'] and 'MASS_DRIFT' in negative['loss'] and 'NEGATIVE_INVENTORY' in negative['negative']
report={'scope':'SYNTHETIC_ROUTING_CONSERVATION_ONLY','airflow':air,'liquid':bolus,'solid_token':solids,'negative_controls':negative,'limitations':['Normalized linear conductance and first-order transfer; no anatomy, viscosity, pressure calibration, airway protection timing, particle contact, CFD or clinical prediction.','Static gate cases, not dynamic human swallow states.']}
(out/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({'scope':report['scope'],'air_cells':len(air),'liquid_cells':len(bolus),'liquid_dt_trials':sum(len(x['trials']) for x in bolus),'solid_cells':len(solids),'max_fine_error':max(x['trials'][-1]['max_error'] for x in bolus),'negative_controls':negative}))
