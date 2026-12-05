"""Independent exact forced response plus homogeneous matrix exponential."""
import collections,json,math,pathlib,sys,numpy as np
from scipy.linalg import expm
P=pathlib.Path(sys.argv[1]);d=json.loads((P/'traces.json').read_text());rows=d['rows'];assert len(rows)==144
groups=collections.defaultdict(list);max_mass=max_bal=max_omit=max_static=0.
for x in rows:
 R,L,C,w,n=(x[k] for k in ('R','L','C','w','n'));T=2*math.pi/w
 # independent complex system solve for canonical x,y, not the experiment admittance expression.
 A=np.array([[0,1/L],[-1/C,-R/L]]);forcing=np.array([0.,1.]);v=np.linalg.solve(1j*w*np.eye(2)-A,forcing)
 Y=v[1]/L;assert Y.real>0
 initial=v.real if x['initial']=='steady' else np.zeros(2);delta=initial-v.real
 err=0.;bal=0.;last=[]
 for a in x['trace']:
  z=np.array([a['x'],a['y']]);t=a['t'];ref=(v*np.exp(1j*w*t)).real+expm(A*t)@delta
  err=max(err,float(np.max(abs(z-ref))));H=.5*(z[0]**2/C+z[1]**2/L);assert abs(H-a['H'])<1e-11
  bal=max(bal,abs(H-x['H0']-a['work']+a['loss']));assert a['loss']>=-1e-12
 assert bal<1e-10 and x['max_step_balance']<1e-10
 qhat=2/n*sum(q*np.exp(-2j*math.pi*k/n) for k,q in x['last_period']);assert abs(qhat-complex(*x['measured_qhat']))<1e-12
 qref=2/n*sum(((v*np.exp(1j*w*k*T/n)).real+expm(A*k*T/n)@delta)[1]/L*np.exp(-2j*math.pi*k/n) for k,q in x['last_period'])
 pherr=abs(qhat-qref);static=abs(1/R-Y);assert math.isfinite(static)
 max_bal=max(max_bal,bal);max_omit=max(max_omit,x['storage_omitted_abs']);max_static=max(max_static,static)
 groups[R,L,C,w,x['initial']].append((n,err,float(pherr),float(abs(qhat-Y)),float(Y.real),float(Y.imag),float(static)))
s=[]
for k,v in sorted(groups.items()):
 v.sort();es=[a[1] for a in v];s.append(dict(R=k[0],L=k[1],C=k[2],w=k[3],initial=k[4],n=[a[0] for a in v],state_max_errors=es,phasor_errors=[a[2] for a in v],steady_phasor_deviation=[a[3] for a in v],analytic_admittance=[v[-1][4],v[-1][5]],constant_resistance_discrepancy=v[-1][6],status='PASS' if es[0]>es[1]>es[2] else 'HELD_REFINEMENT'))
assert len(s)==48 and max_static>.1 and max_omit>.1
r=dict(scope=d['scope'],trials=len(rows),groups=len(s),refinement_holds=sum(x['status']!='PASS' for x in s),max_step_energy_residual=max(x['max_step_balance'] for x in rows),max_checkpoint_energy_residual=max_bal,max_omitted_storage_work=max_omit,max_constant_resistance_admittance_discrepancy=max_static,max_fine_steady_phasor_error=max(x['phasor_errors'][-1] for x in s if x['initial']=='steady'),max_state_error_by_resolution=[max(x['state_max_errors'][i] for x in s) for i in range(3)],cases=s,limits=['Normalized ideal series passive load, not calibrated radiation or a realistic vocal-tract termination. Storage and damping are explicit; no anatomical or perceptual claim.'])
(P/'independent-audit.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r))
