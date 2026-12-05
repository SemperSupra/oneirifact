"""Original normalized staggered pressure/flow graph, prescribed coefficients.
No physiological scale, donor data, true radiation or calibrated airway.
x=C*p, y=L*q; oriented tail-positive incidence.
"""
import json, math, pathlib, sys
from itertools import product
OUT=pathlib.Path(sys.argv[1]);OUT.mkdir(parents=True,exist_ok=True)
def topology(n,side):
    assert n in (4,8) and side in (0,1)
    h=1/n; m=n+(n//2 if side else 0); edges=[(i,i+1) for i in range(n-1)]
    if side:edges+=[(n//2-1,n)]+[(i,i+1) for i in range(n,m-1)]
    terminals=[n-1]+([m-1] if side else [])
    return h,m,edges,terminals
def coeff(n,side,amp,t):
    h,m,edges,_=topology(n,side);assert 0<=amp<1 and math.isfinite(t)
    C=[h*(1+amp*math.cos(2*math.pi*(i+.5)/m)*math.sin(2*math.pi*t)) for i in range(m)]
    L=[h/(1+amp*math.cos(2*math.pi*(i+1)/(len(edges)+1))*math.sin(2*math.pi*t)) for i in range(len(edges))]
    assert min(C+L)>0
    return C,L
def H(x,y,C,L):return .5*(sum(v*v/c for v,c in zip(x,C))+sum(v*v/l for v,l in zip(y,L)))
def solve(A,b):
    A=[r[:] for r in A];b=b[:];n=len(b)
    for k in range(n):
        assert A[k][k]>0
        for i in range(k+1,n):
            v=A[i][k]/A[k][k]
            if v:
                for j in range(k+1,n):A[i][j]-=v*A[k][j]
                b[i]-=v*b[k];A[i][k]=0.
    z=[0.]*n
    for i in range(n-1,-1,-1):z[i]=(b[i]-sum(A[i][j]*z[j] for j in range(i+1,n)))/A[i][i]
    return z
def midpoint(x,y,C,L,R,G,edges,dt):
    # Eliminate edge momentum into a positive-definite nodal midpoint solve.
    n=len(C);d=[l+dt*r/2 for l,r in zip(L,R)]
    A=[[0.]*n for _ in C];rhs=x[:]
    for i,c in enumerate(C):A[i][i]=c+dt*G[i]/2
    for k,(u,v) in enumerate(edges):
        w=dt*dt/(4*d[k]);A[u][u]+=w;A[v][v]+=w;A[u][v]-=w;A[v][u]-=w
        z=dt*y[k]/(2*d[k]);rhs[u]-=z;rhs[v]+=z
    p=solve(A,rhs);q=[(y[k]+dt*(p[u]-p[v])/2)/d[k] for k,(u,v) in enumerate(edges)]
    xx=[2*c*z-v for c,z,v in zip(C,p,x)];yy=[2*l*z-v for l,z,v in zip(L,q,y)]
    flow=[-g*z for g,z in zip(G,p)]
    for z,(u,v) in zip(q,edges):flow[u]-=z;flow[v]+=z
    err=max([abs(v-u-dt*f) for u,v,f in zip(x,xx,flow)]+[abs(yy[k]-y[k]-dt*(p[u]-p[v]-R[k]*q[k])) for k,(u,v) in enumerate(edges)])
    assert err<1e-12
    return xx,yy,dt*sum(r*z*z for r,z in zip(R,q)),dt*sum(g*z*z for g,z in zip(G,p)),dt*sum(g*z for g,z in zip(G,p)),err
def run(n,side,amp,g,steps):
    h,m,edges,terminals=topology(n,side);dt=1/steps;C,L=coeff(n,side,amp,0)
    R=[.05*h]*len(edges);G=[g if i in terminals else 0. for i in range(m)]
    p=[math.cos(math.pi*(i+.5)/n) if i<n else math.cos(math.pi*(n/2-.5)/n) for i in range(m)]
    x=[c*z for c,z in zip(C,p)];y=[0.]*len(edges)
    H0=H(x,y,C,L);M0=sum(x);W=De=Dt=F=0.;trace=[];er=mr=om=sr=0.
    def record(k):trace.append(dict(k=k,t=k*dt,x=x[:],y=y[:],H=H(x,y,C,L),work=W,edge_loss=De,terminal_loss=Dt,terminal_flux=F))
    record(0)
    for k in range(steps):
        Cm,Lm=coeff(n,side,amp,(k+.5)*dt);C1,L1=coeff(n,side,amp,(k+1)*dt)
        H0k=H(x,y,C,L);pre=H(x,y,Cm,Lm)-H0k
        xx,yy,de,dterm,f,res=midpoint(x,y,Cm,Lm,R,G,edges,dt)
        post=H(xx,yy,C1,L1)-H(xx,yy,Cm,Lm);work=pre+post;H1=H(xx,yy,C1,L1)
        er=max(er,abs(H1-H0k-work+de+dterm)/H0);W+=work;De+=de;Dt+=dterm;F+=f
        x,y,C,L=xx,yy,C1,L1;mr=max(mr,abs(sum(x)+F-M0));om=max(om,abs(H1-H0+De+Dt)/H0);sr=max(sr,res)
        if (k+1)%(steps//10)==0:record(k+1)
    assert er<1e-11 and mr<1e-11 and De>=0 and Dt>=0
    if g==0:assert Dt==F==0
    return dict(n=n,side=side,amp=amp,g=g,steps=steps,edges=edges,terminals=terminals,H0=H0,M0=M0,max_step_relative_energy_residual=er,max_mass_residual=mr,max_omitted_work_imbalance=om,max_equation_residual=sr,trace=trace)
# Manufactured branch-junction steady pressure, zero flow (constant areas, sealed).
for n,side in product([4,8],[0,1]):
    h,m,e,term=topology(n,side);c,l=coeff(n,side,0,0);x=[2*z for z in c];y=[0.]*len(e)
    a,b,de,dterm,f,err=midpoint(x,y,c,l,[.05*h]*len(e),[0.]*m,e,.01)
    assert max(abs(u-v) for u,v in zip(x,a))<1e-12 and max(abs(z) for z in b)<1e-12
try:coeff(4,1,1.1,0);raise RuntimeError('invalid area accepted')
except AssertionError:pass
rows=[run(*z) for z in product([4,8],[0,1],[0.,.2],[0.,.4],[100,200,400])]
assert len(rows)==48 and all(len(r['trace'])==11 for r in rows)
(OUT/'traces.json').write_text(json.dumps({'scope':'NORMALIZED_BRANCHED_ACOUSTIC_GRAPH_RESISTIVE_TERMINATIONS_ONLY','rows':rows},indent=2)+'\n')
print('48 frozen graph/area/termination/time trials; junction and signed flux balance passed')
