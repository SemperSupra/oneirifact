"""Original normalized 1-D acoustic chain, sealed ends, prescribed moving coefficients.
No physiological scale, donor geometry, vocal fold, actual gas flow or voice claim.
Canonical compression x=C*p and momentum y=L*q; oriented pressure/flow power ports.
"""
import json, math, pathlib, sys
from itertools import product
OUT=pathlib.Path(sys.argv[1]); OUT.mkdir(parents=True,exist_ok=True)
def coeff(n,a,t):
    assert isinstance(n,int) and n>=2 and 0<=a<1 and math.isfinite(t)
    h=1/n
    area=lambda z: 1+a*math.cos(2*math.pi*z)*math.sin(2*math.pi*t)
    C=[h*area((i+.5)*h) for i in range(n)]
    L=[h/area((j+1)*h) for j in range(n-1)]
    assert min(C+L)>0
    return C,L
def energy(x,y,C,L):
    return .5*(sum(v*v/c for v,c in zip(x,C))+sum(v*v/l for v,l in zip(y,L)))
def tridiag(d,e,b):
    d=d[:]; b=b[:]; m=len(d)
    for i in range(1,m):
        assert d[i-1]>0
        z=e[i-1]/d[i-1]; d[i]-=z*e[i-1]; b[i]-=z*b[i-1]
    assert d[-1]>0
    x=[0.]*m; x[-1]=b[-1]/d[-1]
    for i in range(m-2,-1,-1): x[i]=(b[i]-e[i]*x[i+1])/d[i]
    return x
def step(x,y,C,L,R,dt):
    # Eliminated midpoint equations: symmetric tridiagonal positive definite q system.
    m=len(y); n=m+1; a=.25*dt*dt
    d=[L[i]+.5*dt*R[i]+a*(1/C[i]+1/C[i+1]) for i in range(m)]
    e=[-a/C[i+1] for i in range(m-1)]
    rhs=[y[i]+.5*dt*(x[i]/C[i]-x[i+1]/C[i+1]) for i in range(m)]
    q=tridiag(d,e,rhs)
    flow=[0.]+q+[0.]
    xx=[x[i]+dt*(flow[i]-flow[i+1]) for i in range(n)]
    yy=[2*L[i]*q[i]-y[i] for i in range(m)]
    D=dt*sum(r*v*v for r,v in zip(R,q))
    # Midpoint pressure difference independently checks unreduced update.
    pp=[(u+v)/(2*c) for u,v,c in zip(x,xx,C)]
    residual=max(abs(yy[i]-y[i]-dt*(pp[i]-pp[i+1]-R[i]*q[i])) for i in range(m))
    assert residual<1e-12
    return xx,yy,D,residual
def run(n,amp,damping,steps):
    dt=1/steps; h=1/n; C,L=coeff(n,amp,0)
    x=[c*math.cos(math.pi*(i+.5)*h) for i,c in enumerate(C)]; y=[0.]*(n-1)
    R=[damping*h]*(n-1)
    H0=energy(x,y,C,L); M0=sum(x); W=D=0.; er=mr=om=sr=0.; trace=[]
    def record(k):
        trace.append(dict(k=k,t=k*dt,x=x[:],y=y[:],H=energy(x,y,C,L),work=W,loss=D))
    record(0)
    for k in range(steps):
        Cm,Lm=coeff(n,amp,(k+.5)*dt); C1,L1=coeff(n,amp,(k+1)*dt)
        H=energy(x,y,C,L); pre=energy(x,y,Cm,Lm)-H
        xx,yy,loss,res=step(x,y,Cm,Lm,R,dt)
        post=energy(xx,yy,C1,L1)-energy(xx,yy,Cm,Lm)
        work=pre+post; H1=energy(xx,yy,C1,L1)
        er=max(er,abs(H1-H-work+loss)/H0); sr=max(sr,res)
        W+=work; D+=loss; x,y,C,L=xx,yy,C1,L1
        mr=max(mr,abs(sum(x)-M0)); om=max(om,abs(H1-H0+D)/H0)
        if (k+1)%(steps//10)==0:record(k+1)
    assert er<1e-11 and mr<1e-11 and D>=0
    return dict(n=n,amp=amp,damping=damping,steps=steps,H0=H0,M0=M0,max_step_relative_energy_residual=er,max_mass_residual=mr,max_omitted_work_imbalance=om,max_momentum_equation_residual=sr,trace=trace)
try: coeff(8,1.1,0); raise RuntimeError("invalid area accepted")
except AssertionError: pass
rows=[run(n,a,r,s) for n,a,r,s in product([8,16,32],[0.,.2],[0.,.1],[100,200,400])]
assert len(rows)==36 and all(len(r['trace'])==11 for r in rows)
(OUT/'traces.json').write_text(json.dumps({'scope':'NORMALIZED_1D_CLOSED_ACOUSTIC_CHAIN_ONLY','grid_cells':[8,16,32],'area_amplitudes':[0,.2],'damping':[0,.1],'steps':[100,200,400],'rows':rows},indent=2)+'\n')
print("36 frozen grid/area/damping/timestep cells; discrete energy and mass checks passed")
