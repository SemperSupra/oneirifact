"""Independent pressure/flow RK4 reference (different state representation).
Analytic uniform standing-mode controls; retain all adverse or unresolved results.
"""
import json, math, pathlib, sys
from collections import defaultdict
P=pathlib.Path(sys.argv[1]); doc=json.loads((P/'traces.json').read_text())
rows=doc['rows']; assert len(rows)==36
def close(a,b,t=2e-10): assert abs(a-b)<=t*max(1.,abs(a),abs(b)),(a,b)
def coeff(n,a,t):
    h=1/n; w=2*math.pi; s=math.sin(w*t); ds=w*math.cos(w*t)
    c=[]; cd=[]; l=[]; ld=[]
    for i in range(n):
        k=a*math.cos(w*(i+.5)/n); c.append(h*(1+k*s)); cd.append(h*k*ds)
    for j in range(1,n):
        k=a*math.cos(w*j/n); z=1+k*s; l.append(h/z); ld.append(-h*k*ds/z**2)
    assert min(c+l)>0
    return c,cd,l,ld
def deriv(n,a,r,t,state):
    c,cd,l,ld=coeff(n,a,t); p=state[:n]; q=state[n:2*n-1]; f=[0.]+q+[0.]; R=r/n
    dp=[(f[i]-f[i+1]-cd[i]*p[i])/c[i] for i in range(n)]
    dq=[(p[i]-p[i+1]-(R+ld[i])*q[i])/l[i] for i in range(n-1)]
    w=-.5*(sum(k*v*v for k,v in zip(cd,p))+sum(k*v*v for k,v in zip(ld,q)))
    d=R*sum(v*v for v in q)
    return dp+dq+[w,d]
def ref(n,a,r,steps):
    z=[math.cos(math.pi*(i+.5)/n) for i in range(n)]+[0.]*(n+1)
    dt=1/steps; out=[z[:]]
    def add(z,k,s): return [v+s*d for v,d in zip(z,k)]
    for k in range(steps):
        t=k*dt; k1=deriv(n,a,r,t,z); k2=deriv(n,a,r,t+dt/2,add(z,k1,dt/2))
        k3=deriv(n,a,r,t+dt/2,add(z,k2,dt/2)); k4=deriv(n,a,r,t+dt,add(z,k3,dt))
        z=[v+dt*(a+2*b+2*c+d)/6 for v,a,b,c,d in zip(z,k1,k2,k3,k4)]
        if (k+1)%(steps//10)==0:out.append(z[:])
    return out
def rms(a,b):
    return math.sqrt(sum((x-y)**2 for v,w in zip(a,b) for x,y in zip(v,w))/sum(len(v) for v in a))
groups=defaultdict(list)
for row in rows: groups[row['n'],row['amp'],row['damping']].append(row)
assert len(groups)==12
summary=[]
for (n,a,r),group in sorted(groups.items()):
    assert sorted(x['steps'] for x in group)==[100,200,400]
    coarse=ref(n,a,r,2000); fine=ref(n,a,r,4000); ref_error=rms(coarse,fine)
    assert ref_error<2e-6,(n,a,r,ref_error)
    omega=2*n*math.sin(math.pi/(2*n)); mode_omega=math.sqrt(omega**2-r*r/4)
    if a==0:
        for i,z in enumerate(fine):
            t=i/10; factor=math.exp(-r*t/2)*(math.cos(mode_omega*t)+r/(2*mode_omega)*math.sin(mode_omega*t))
            assert max(abs(p-factor*math.cos(math.pi*(j+.5)/n)) for j,p in enumerate(z[:n]))<2e-6
    errors=[]; works=[]; omitted=[]
    for row in sorted(group,key=lambda x:x['steps']):
        trace=row['trace']; H0=row['H0']; m0=row['M0']; reconstructed=[]; max_balance=0
        for i,z in enumerate(trace):
            close(z['t'],i/10); c,cd,l,ld=coeff(n,a,z['t'])
            p=[v/k for v,k in zip(z['x'],c)]; q=[v/k for v,k in zip(z['y'],l)]
            H=.5*(sum(k*v*v for k,v in zip(c,p))+sum(k*v*v for k,v in zip(l,q)))
            close(H,z['H']); close(sum(z['x']),m0)
            max_balance=max(max_balance,abs(H-H0-z['work']+z['loss'])/H0)
            assert z['loss']>=-1e-12
            reconstructed.append(p+q+[z['work'],z['loss']])
        assert max_balance<1e-10
        assert row['max_step_relative_energy_residual']<1e-11
        errors.append(rms([z[:-2] for z in reconstructed],[z[:-2] for z in fine]))
        works.append(max(abs(z[-2]-w[-2])/H0 for z,w in zip(reconstructed,fine)))
        omitted.append(max(abs(z['H']-H0+z['loss'])/H0 for z in trace))
        if a==0: assert omitted[-1]<1e-10
        else: assert omitted[-1]>1e-4,("omitted-work negative not detected",n,a,r)
    status='SAMPLED_REFINEMENT_PASS' if errors[2]<errors[1]<errors[0] else 'HELD_REFINEMENT'
    summary.append(dict(n=n,amp=a,damping=r,independent_reference_refinement_rms=ref_error,discrete_mode_omega=omega,continuum_frequency_abs_error=abs(omega-math.pi),state_rms_errors=errors,work_errors=works,omitted_work_imbalances=omitted,status=status))
fixed=sorted([x for x in summary if x['amp']==x['damping']==0],key=lambda x:x['n'])
assert fixed[2]['continuum_frequency_abs_error']<fixed[1]['continuum_frequency_abs_error']<fixed[0]['continuum_frequency_abs_error']
receipt={'scope':doc['scope'],'cases':summary,'cells':36,'refinement_holds':sum(x['status']!='SAMPLED_REFINEMENT_PASS' for x in summary),'max_step_energy_residual':max(x['max_step_relative_energy_residual'] for x in rows),'limits':['Prescribed 1D normalized linear acoustic chain, not variable-topology closure, calibrated 3D fluid/airway, biological geometry, voice or perception.','Independent ODE per spatial grid and analytic uniform standing-mode controls; no continuum variable-area convergence certificate.']}
(P/'independent-audit.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt))
