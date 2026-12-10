"""Original normalized 4-DOF coupled mechanical reference witness.
No anatomy, human parameters, dosage, clinical or treatment predictions.
The purpose is to falsify wiring/solver errors before real donor integration.
"""
import json,math,pathlib,sys,hashlib
out=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else 'craniofacial-causal-evidence')
out.mkdir(parents=True,exist_ok=True)
# Ordering: left deep actuator node, left exterior node, right deep, right exterior.
# Springs connect deep to rigid anchor, exterior to rigid anchor, deep to exterior
# and exterior to the opposite exterior. All quantities are normalized.
BASE={
 'nerve':[1.,1.], 'junction':[1.,1.], 'capacity':[1.,1.],
 'deep_anchor':[8.,8.], 'skin_anchor':[5.,5.], 'deep_skin':[11.,11.],
 'cross_skin':3., 'mass':[1.,1.,1.,1.], 'damping':[3.,3.,3.,3.],
 'fluid_load':[0.,0.], 'nerve_tau':[.04,.04], 'activation_tau':[.08,.08]
}
CASES=[
 ('healthy',{}),
 ('left_nerve_loss',{'nerve':[.25,1.]}),
 ('left_transmission_loss',{'junction':[.25,1.]}),
 ('left_force_capacity_loss',{'capacity':[.25,1.]}),
 ('left_local_stiffness',{'skin_anchor':[12.,5.]}),
 ('left_fluid_load',{'fluid_load':[.5,0.]}),
 ('bilateral_mass_support_change',{'mass':[1.,1.8,1.,1.8],'skin_anchor':[7.,7.]}),
 ('left_delayed_nerve',{'nerve_tau':[.24,.04]}),
 ('combined_left_transmission_and_stiffness',{'junction':[.25,1.],'skin_anchor':[12.,5.]})
]
def config(patch):
    p={k:patch.get(k,v) for k,v in BASE.items()}
    for key in ['nerve','junction','capacity']:
        assert len(p[key])==2 and all(math.isfinite(x) and 0<=x<=1 for x in p[key])
    for key in ['deep_anchor','skin_anchor','deep_skin','nerve_tau','activation_tau']:
        assert len(p[key])==2 and all(math.isfinite(x) and x>0 for x in p[key])
    for key in ['mass','damping']:
        assert len(p[key])==4 and all(math.isfinite(x) and x>0 for x in p[key])
    assert len(p['fluid_load'])==2 and all(math.isfinite(x) for x in p['fluid_load'])
    assert math.isfinite(p['cross_skin']) and p['cross_skin']>0
    assert set(patch)<=set(BASE)
    return p
def add_spring(K,i,j,k):
    K[i][i]+=k
    if j is not None:
        K[j][j]+=k;K[i][j]-=k;K[j][i]-=k
def stiffness(p):
    K=[[0.]*4 for _ in range(4)]
    for s,i in enumerate((0,2)):
        add_spring(K,i,None,p['deep_anchor'][s])
        add_spring(K,i+1,None,p['skin_anchor'][s])
        add_spring(K,i,i+1,p['deep_skin'][s])
    add_spring(K,1,3,p['cross_skin'])
    return K
def solve(A,b):
    # Independent static reference by pivoted Gaussian elimination.
    rows=[list(r)+[v] for r,v in zip(A,b)]
    for i in range(len(b)):
        k=max(range(i,len(b)),key=lambda j:abs(rows[j][i]));rows[i],rows[k]=rows[k],rows[i]
        assert abs(rows[i][i])>1e-12
        scale=rows[i][i];rows[i]=[x/scale for x in rows[i]]
        for j in range(len(b)):
            if j!=i:
                t=rows[j][i];rows[j]=[x-t*y for x,y in zip(rows[j],rows[i])]
    return [r[-1] for r in rows]
def command(t):
    # Continuous smoothstep rise from 0 to 1, hold, and recovery.
    if t<.4:
        s=max(0.,t/.4);return s*s*(3-2*s)
    if t<1.6:return 1.
    if t<2.0:
        s=(2.0-t)/.4;return s*s*(3-2*s)
    return 0.
def run(p,dt,T=4.,rest=False):
    K=stiffness(p);fluid=[0.,p['fluid_load'][0],0.,p['fluid_load'][1]]
    # state = two motor nerve signals, two activation signals, x[4], v[4].
    # initialize at passive static equilibrium; no fake surface position override.
    initial=solve(K,fluid)
    y=[0.]*4+initial+[0.]*4
    def rhs(t,y):
        n=y[:2];a=y[2:4];x=y[4:8];v=y[8:12];u=0. if rest else command(t)
        dn=[(u*p['nerve'][s]-n[s])/p['nerve_tau'][s] for s in range(2)]
        da=[(n[s]*p['junction'][s]-a[s])/p['activation_tau'][s] for s in range(2)]
        F=[a[0]*p['capacity'][0],fluid[1],a[1]*p['capacity'][1],fluid[3]]
        dv=[(F[i]-sum(K[i][j]*x[j] for j in range(4))-p['damping'][i]*v[i])/p['mass'][i] for i in range(4)]
        return dn+da+v+dv
    def shift(a,b,c):return [x+c*z for x,z in zip(a,b)]
    N=round(T/dt);assert abs(N*dt-T)<1e-10
    stride=round(.02/dt);assert abs(stride*dt-.02)<1e-10
    rows=[]
    for i in range(N+1):
        t=i*dt
        if i%stride==0:
            a=y[2:4];x=y[4:8];v=y[8:12]
            residual=rhs(t,y)[8:12]
            rows.append({'t':round(t,8),'command':0. if rest else command(t),'nerve':y[:2],'activation':a,'force':[a[s]*p['capacity'][s] for s in range(2)],'deep':[x[0],x[2]],'surface':[x[1],x[3]],'surface_delta':[x[1]-initial[1],x[3]-initial[3]],'velocity':v,'acceleration':residual})
        if i==N:break
        a=rhs(t,y);b=rhs(t+dt/2,shift(y,a,dt/2));c=rhs(t+dt/2,shift(y,b,dt/2));d=rhs(t+dt,shift(y,c,dt))
        y=[z+dt*(a[k]+2*b[k]+2*c[k]+d[k])/6 for k,z in enumerate(y)]
        assert all(math.isfinite(x) for x in y)
        assert max(abs(x) for x in y)<100
    return rows,initial,K
def maxdiff(a,b,key):
    assert len(a)==len(b) and all(x['t']==y['t'] for x,y in zip(a,b))
    return max(abs(u-v) for x,y in zip(a,b) for u,v in zip(x[key],y[key]))
def sample(rows,t):
    return min(rows,key=lambda x:abs(x['t']-t))
def peak(rows):
    return [max(abs(r['surface_delta'][i]) for r in rows) for i in range(2)]
def check_sym(rows):
    return max(abs(r['surface'][0]-r['surface'][1]) for r in rows)
report={'schema':'oneirifact.rdte.craniofacial-causal-control/v1','scope':'NORMALIZED_SYNTHETIC_4DOF_MECHANICAL_ORACLE_ONLY','cases':[],'limits':['Original abstract normalized mechanical system; no measured tissue/muscle properties, anatomical geometry or physiological time scales.','Transmission loss is an abstract gain, not a Botox dose/effect model. Nerve injury, swelling, weight and stiffness cases are engineering perturbations, not clinical outcomes.','No facial mesh deformation or tissue/contact acceptance. This is a solver/causal contract witness for later donor-calibrated integration.']}
for name,patch in CASES:
    p=config(patch);coarse,initial,K=run(p,.004);fine,_,_=run(p,.002);finer,_,_=run(p,.001)
    e1=maxdiff(coarse,fine,'surface');e2=maxdiff(fine,finer,'surface')
    assert e2<2e-6 and e2<=max(e1*.5,1e-12),('time step convergence',name,e1,e2)
    assert maxdiff(fine,run(p,.002)[0],'surface')==0,'Deterministic reset'
    # Independent static-force limit and residual, separate from transient.
    full=[p['nerve'][0]*p['junction'][0]*p['capacity'][0],p['fluid_load'][0],p['nerve'][1]*p['junction'][1]*p['capacity'][1],p['fluid_load'][1]]
    stat=solve(K,full);res=max(abs(sum(K[i][j]*stat[j] for j in range(4))-full[i]) for i in range(4));assert res<1e-12
    zero,_,_=run(p,.002,rest=True);assert max(abs(v) for r in zero for v in r['surface_delta'])<1e-12
    summary={'id':name,'parameters':p,'baseline_surface':[initial[1],initial[3]],'peak_surface_delta':peak(finer),'max_symmetry_error':check_sym(finer),'static_force':full,'static_equilibrium':stat,'static_residual':res,'coarse_fine_error':e1,'fine_finer_error':e2,'sample_1s':sample(finer,1.0)}
    file=name+'-timeline.json';raw=(json.dumps({'summary':summary,'rows':finer},indent=2)+'\n').encode();(out/file).write_bytes(raw)
    summary['timeline']={'file':file,'sha256':hashlib.sha256(raw).hexdigest(),'frames':len(finer)}
    report['cases'].append(summary)
by={c['id']:c for c in report['cases']};h=by['healthy'];n=by['left_nerve_loss'];j=by['left_transmission_loss'];f=by['left_force_capacity_loss'];s=by['left_local_stiffness'];fluid=by['left_fluid_load']
assert h['max_symmetry_error']<1e-12
assert n['sample_1s']['nerve'][0]<h['sample_1s']['nerve'][0]
assert j['sample_1s']['nerve'][0]==h['sample_1s']['nerve'][0] and j['sample_1s']['activation'][0]<h['sample_1s']['activation'][0]
assert f['sample_1s']['activation'][0]==h['sample_1s']['activation'][0] and f['sample_1s']['force'][0]<h['sample_1s']['force'][0]
assert n['peak_surface_delta'][0]<h['peak_surface_delta'][0] and j['peak_surface_delta'][0]<h['peak_surface_delta'][0]
assert s['sample_1s']['force']==h['sample_1s']['force'] and s['peak_surface_delta'][0]<h['peak_surface_delta'][0]
assert fluid['baseline_surface'][0]>h['baseline_surface'][0] and fluid['sample_1s']['force']==h['sample_1s']['force']
assert by['left_delayed_nerve']['sample_1s']['nerve'][0]<h['sample_1s']['nerve'][0]
for invalid in [{'nerve':[1,1.1]},{'mass':[1,0,1,1]},{'skin_anchor':[float('nan'),5]},{'unknown':0}]:
    try:config(invalid)
    except AssertionError:continue
    raise AssertionError('Invalid input accepted')
report['checks']={'source_command_unchanged':True,'mechanical_coupling':True,'separate_nerve_junction_force_state':True,'rest_equilibrium':True,'static_residual':True,'dt_convergence':True,'deterministic_reset':True,'invalid_inputs_rejected':4}
(out/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
# Portable visual comparison of actual computed output curves, normalized units.
colors=['#2563eb','#c2410c','#0f766e','#7c3aed','#44403c','#be185d','#475569','#ca8a04','#059669']
W,H=860,490;left,top=60,40;pw,ph=570,390
curves=[]
for c in report['cases']:
    rows=json.loads((out/c['timeline']['file']).read_text())['rows'];curves.append(rows)
ymax=max(r['surface_delta'][0] for rows in curves for r in rows)*1.12
ymin=min(0,min(r['surface_delta'][0] for rows in curves for r in rows))-.005
svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}"><rect width="{W}" height="{H}" fill="white"/><text x="20" y="24" font-size="16" font-family="sans-serif">Abstract causal witness — left exterior displacement, normalized units</text>']
for k in range(5):
    x=left+pw*k/4;svg.append(f'<path d="M{x} {top}V{top+ph}" stroke="#ddd"/><text x="{x}" y="{top+ph+20}" text-anchor="middle" font-size="11">{k}</text>')
for i,(c,rows) in enumerate(zip(report['cases'],curves)):
    pts=' '.join(f'{left+pw*r["t"]/4:.2f},{top+ph*(ymax-r["surface_delta"][0])/(ymax-ymin):.2f}' for r in rows)
    svg.append(f'<polyline points="{pts}" fill="none" stroke="{colors[i]}" stroke-width="1.7"/><path d="M650 {top+17*i}h18" stroke="{colors[i]}" stroke-width="2"/><text x="673" y="{top+17*i+4}" font-size="10" font-family="sans-serif">{c["id"]}</text>')
svg.append('<text x="60" y="476" font-size="11" font-family="sans-serif">Normalized time; synthetic engineering test only, not a clinical or anatomical model.</text></svg>')
(out/'comparison.svg').write_text(''.join(svg))
print(json.dumps({'scope':report['scope'],'cases':[{k:c[k] for k in ('id','peak_surface_delta','baseline_surface','fine_finer_error','static_residual')} for c in report['cases']],'checks':report['checks']}))
