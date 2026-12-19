"""Independent continuous pressure/flow RK4, alternative state coordinates."""
import json, math, pathlib, sys
from collections import defaultdict
P=pathlib.Path(sys.argv[1]);doc=json.loads((P/'traces.json').read_text());rows=doc['rows'];assert len(rows)==48
def close(a,b,t=2e-10):assert abs(a-b)<=t*max(1.,abs(a),abs(b)),(a,b)
def topology(n,side):
    m=n+n//2*side;e=list(zip(range(n-1),range(1,n)))
    if side:e.extend([(n//2-1,n)]+list(zip(range(n,m-1),range(n+1,m))))
    return m,e,[n-1]+([m-1] if side else [])
def coeff(n,m,ne,a,t):
    w=2*math.pi;s=math.sin(w*t);ds=w*math.cos(w*t);c=[];cd=[];l=[];ld=[]
    for i in range(m):
        k=a*math.cos(w*(i+.5)/m);c.append((1+k*s)/n);cd.append(k*ds/n)
    for j in range(ne):
        k=a*math.cos(w*(j+1)/(ne+1));z=1+k*s;l.append(1/(n*z));ld.append(-k*ds/(n*z*z))
    return c,cd,l,ld
def make(n,side,a,g):
    m,e,term=topology(n,side);ne=len(e);R=.05/n
    G=[g if i in term else 0 for i in range(m)]
    def f(t,z):
        c,cd,l,ld=coeff(n,m,ne,a,t);p=z[:m];q=z[m:m+ne];f=[-G[i]*p[i] for i in range(m)]
        for k,(u,v) in enumerate(e):f[u]-=q[k];f[v]+=q[k]
        dp=[(v-cd[i]*p[i])/c[i] for i,v in enumerate(f)]
        dq=[(p[u]-p[v]-(R+ld[k])*q[k])/l[k] for k,(u,v) in enumerate(e)]
        w=-.5*(sum(k*v*v for k,v in zip(cd,p))+sum(k*v*v for k,v in zip(ld,q)))
        return dp+dq+[w,R*sum(v*v for v in q),sum(k*v*v for k,v in zip(G,p)),sum(k*v for k,v in zip(G,p))]
    z=[math.cos(math.pi*(i+.5)/n) if i<n else math.cos(math.pi*(n/2-.5)/n) for i in range(m)]+[0.]*(ne+4)
    return z,f
def ref(n,side,a,g,steps):
    z,f=make(n,side,a,g);dt=1/steps;out=[z[:]]
    def add(z,k,s):return [v+s*d for v,d in zip(z,k)]
    for k in range(steps):
        t=k*dt;k1=f(t,z);k2=f(t+dt/2,add(z,k1,dt/2));k3=f(t+dt/2,add(z,k2,dt/2));k4=f(t+dt,add(z,k3,dt))
        z=[v+dt*(a+2*b+2*c+d)/6 for v,a,b,c,d in zip(z,k1,k2,k3,k4)]
        if (k+1)%(steps//10)==0:out.append(z[:])
    return out
def rms(a,b):
    return math.sqrt(sum((x-y)**2 for v,w in zip(a,b) for x,y in zip(v,w))/sum(len(v) for v in a))
groups=defaultdict(list)
for row in rows:groups[row['n'],row['side'],row['amp'],row['g']].append(row)
assert len(groups)==16
summary=[]
for (n,side,a,g),group in sorted(groups.items()):
    m,e,term=topology(n,side);ne=len(e);assert sorted(x['steps'] for x in group)==[100,200,400]
    coarse=ref(n,side,a,g,2000);fine=ref(n,side,a,g,4000);re=rms(coarse,fine);assert re<1e-6
    # Analytic uniform straight sealed standing mode (damped edge law).
    if side==0 and a==0 and g==0:
        omega=2*n*math.sin(math.pi/(2*n));r=.05;w=math.sqrt(omega*omega-r*r/4)
        for i,z in enumerate(fine):
            t=i/10;v=math.exp(-r*t/2)*(math.cos(w*t)+r/(2*w)*math.sin(w*t))
            assert max(abs(p-v*math.cos(math.pi*(j+.5)/n)) for j,p in enumerate(z[:n]))<2e-6
    err=[];work=[];port=[];om=[];final_loss=[];balances=[]
    for row in sorted(group,key=lambda x:x['steps']):
        assert [tuple(x) for x in row['edges']]==e and row['terminals']==term
        h0=row['H0'];m0=row['M0'];recovered=[];maxb=0.
        for i,z in enumerate(row['trace']):
            close(z['t'],i/10);c,cd,l,ld=coeff(n,m,ne,a,z['t']);p=[v/k for v,k in zip(z['x'],c)];q=[v/k for v,k in zip(z['y'],l)]
            h=.5*(sum(k*v*v for k,v in zip(c,p))+sum(k*v*v for k,v in zip(l,q)));close(h,z['H']);close(sum(z['x'])+z['terminal_flux'],m0)
            maxb=max(maxb,abs(h-h0-z['work']+z['edge_loss']+z['terminal_loss'])/h0)
            assert z['edge_loss']>=-1e-12 and z['terminal_loss']>=-1e-12
            recovered.append(p+q+[z['work'],z['edge_loss'],z['terminal_loss'],z['terminal_flux']])
        assert maxb<1e-10 and row['max_step_relative_energy_residual']<1e-11
        if g==0:assert row['trace'][-1]['terminal_loss']==row['trace'][-1]['terminal_flux']==0
        else:assert row['trace'][-1]['terminal_loss']>0
        if a==0:assert row['max_omitted_work_imbalance']<1e-10
        else:assert row['max_omitted_work_imbalance']>1e-5
        err.append(rms([z[:-4] for z in recovered],[z[:-4] for z in fine]))
        work.append(max(abs(z[-4]-w[-4])/h0 for z,w in zip(recovered,fine)))
        port.append(max(abs(z[-1]-w[-1]) for z,w in zip(recovered,fine)))
        om.append(row['max_omitted_work_imbalance']);balances.append(maxb);final_loss.append(row['trace'][-1]['terminal_loss'])
    summary.append(dict(n=n,side=side,amp=a,g=g,ref_error=re,state_errors=err,work_errors=work,terminal_flux_errors=port,omitted_work_imbalance=om,terminal_losses=final_loss,max_balance=max(balances),status='SAMPLED_REFINEMENT_PASS' if err[2]<err[1]<err[0] else 'HELD_REFINEMENT'))
receipt=dict(scope=doc['scope'],trials=len(rows),groups=len(groups),refinement_holds=sum(x['status']!='SAMPLED_REFINEMENT_PASS' for x in summary),max_step_energy_residual=max(x['max_step_relative_energy_residual'] for x in rows),max_mass_residual=max(x['max_mass_residual'] for x in rows),max_omitted_work=max(x['max_omitted_work_imbalance'] for x in rows),cases=summary,limits=['Normalized graph only, linear prescribed coefficients; terminal resistive admittance is a boundary comparator, not vocal radiation or physiological impedance.','No variable topology closure, 3D gas dynamics, or voice/perceptual claim.'])
(P/'independent-audit.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt))
