"""Original normalized hybrid acoustic graph. Event model is absorbing reset,
not a physiological valve or impact law. x=C*p; y=L*q; closed branch has y=0.
"""
import json,math,pathlib,sys
from itertools import product
OUT=pathlib.Path(sys.argv[1]);OUT.mkdir(parents=True,exist_ok=True)
C0=(1.,.8);L=(.6,.4);R=(.07,.04);EVENTS=(237,613);END=1000
def energy(z,C):return .5*(sum(z[i]**2/C[i] for i in range(3))+sum(z[3+i]**2/L[i] for i in range(2)))
def rhs(z,C,opened):
    p=[z[i]/C[i] for i in range(3)];q=z[3]/L[0];v=z[4]/L[1] if opened else 0.
    return [-q-v,q,v,p[0]-p[1]-R[0]*q,p[0]-p[2]-R[1]*v if opened else 0.]
def solve(A,b):
    A=[v[:] for v in A];b=b[:];n=len(b)
    for k in range(n):
        pivot=max(range(k,n),key=lambda i:abs(A[i][k]));A[k],A[pivot]=A[pivot],A[k];b[k],b[pivot]=b[pivot],b[k]
        assert abs(A[k][k])>1e-12
        for i in range(k+1,n):
            w=A[i][k]/A[k][k]
            for j in range(k,n):A[i][j]-=w*A[k][j]
            b[i]-=w*b[k]
    z=[0.]*n
    for i in range(n-1,-1,-1):z[i]=(b[i]-sum(A[i][j]*z[j] for j in range(i+1,n)))/A[i][i]
    return z
def midpoint(z,C,opened,dt):
    n=len(z);cols=[rhs([float(j==k) for j in range(n)],C,opened) for k in range(n)]
    v=rhs(z,C,opened);A=[[float(i==j)-.5*dt*cols[j][i] for j in range(n)] for i in range(n)]
    zz=solve(A,[z[i]+.5*dt*v[i] for i in range(n)])
    mid=[(a+b)/2 for a,b in zip(z,zz)];q=[mid[3]/L[0],mid[4]/L[1] if opened else 0.]
    D=dt*sum(r*x*x for r,x in zip(R,q));assert abs(energy(zz,C)-energy(z,C)+D)<1e-12
    if not opened:assert zz[4]==0. and abs(zz[2]-z[2])<1e-13
    return zz,D
def run(c,flow,step,mode):
    C=C0+(c,);z=[1.,.2,.35,.1,flow];M0=sum(z[:3]);H0=energy(z,C);D=J=0.;opened=True;trace=[];events=[]
    clocks=EVENTS if mode=='aligned' else tuple(((x+step-1)//step)*step for x in EVENTS)
    assert 0<clocks[0]<clocks[1]<END
    def record(t,phase):trace.append(dict(t_ms=t,phase=phase,z=z[:],opened=opened,H=energy(z,C),resistive_loss=D,closure_loss=J))
    record(0,'regular');t=0
    stops=sorted(set(range(step,END+1,step))|set(range(100,END+1,100))|set(clocks)|{END})
    for target in stops:
        z,d=midpoint(z,C,opened,(target-t)/1000);D+=d;t=target
        if t in clocks:
            record(t,'pre');pre=z[:];before=energy(z,C)
            if t==clocks[0]:
                assert opened;opened=False;z[4]=0.;loss=before-energy(z,C);J+=loss
                assert loss>=0 and abs(loss-pre[4]**2/(2*L[1]))<1e-12
            else:
                assert not opened and z[4]==0.;opened=True;loss=0.
            events.append(dict(t_ms=t,kind='close' if not opened else 'open',pre=pre,post=z[:],loss=loss))
            record(t,'post')
        elif t%100==0:record(t,'regular')
        assert abs(sum(z[:3])-M0)<1e-12 and abs(energy(z,C)-H0+D+J)<1e-12
    return dict(c=c,flow=flow,step_ms=step,mode=mode,C=C,L=L,R=R,H0=H0,M0=M0,events=events,trace=trace,omitted_reset_loss_error=J/H0)
rows=[run(*z) for z in product([.5,1.],[ -.25,0.,.25],[20,10,5],['aligned','snapped'])]
assert len(rows)==36 and any(x['omitted_reset_loss_error']>1e-4 for x in rows)
(OUT/'traces.json').write_text(json.dumps({'scope':'NORMALIZED_ABSORBING_HYBRID_BRANCH_EVENT_ONLY','rows':rows},indent=2)+'\n')
print('36 aligned/snapped frozen event trials; signed mass and explicit closure loss conserved')
