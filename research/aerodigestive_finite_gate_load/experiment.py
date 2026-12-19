"""Normalized finite-rate positive-area branch, with passive dynamic terminal.
Canonical inventory/momentum states; no true closure, human geometry or physiology.
"""
import json,math,pathlib,sys,itertools
import numpy as np
OUT=pathlib.Path(sys.argv[1]);OUT.mkdir(parents=True,exist_ok=True)
C=np.array([1.,.8,.65]);L0=.6;LB=.4;LT=.3;CT=.7;RT=.6
def area(t,floor,ramp):
    assert 0<floor<1 and 0<ramp<.4
    if t<.2:return 1.
    if t<.2+ramp:return 1-(1-floor)*(.5-.5*math.cos(math.pi*(t-.2)/ramp))
    if t<.6:return floor
    if t<.6+ramp:return floor+(1-floor)*(.5-.5*math.cos(math.pi*(t-.6)/ramp))
    return 1.
def coeff(t,floor,ramp):
    a=area(t,floor,ramp)
    return LB/a,.04/(a*a)
def H(z,l,mode):
    return .5*(np.sum(z[:3]**2/C)+z[3]**2/L0+z[4]**2/l+(z[5]**2/CT+z[6]**2/LT if mode=='dynamic' else 0))
def rhs(z,l,r,mode):
    p=z[:3]/C;q=z[3]/L0;v=z[4]/l
    u=z[6]/LT if mode=='dynamic' else p[2]/RT
    return np.array([-q-v,q,v-u,p[0]-p[1]-.07*q,p[0]-p[2]-r*v,u if mode=='dynamic' else 0.,p[2]-z[5]/CT-RT*u if mode=='dynamic' else 0.])
def run(floor,ramp,initial,mode,steps):
    dt=1/steps;z=np.array([1.,.2,.35,.1,initial,0.,0.]);l,r=coeff(0,floor,ramp);h0=H(z,l,mode);m0=float(np.sum(z[:3]));W=D=F=0.;trace=[];maxbal=maxmass=maxomit=0.;max_low=0.;reverse=0
    def snap(k):
        a=area(k*dt,floor,ramp)
        trace.append(dict(k=k,t=k*dt,area=a,z=z.tolist(),H=float(H(z,LB/a,mode)),work=float(W),loss=float(D),external_inventory=float(F)))
    snap(0)
    for k in range(steps):
        lm,rm=coeff((k+.5)*dt,floor,ramp);l1,_=coeff((k+1)*dt,floor,ramp)
        A=np.column_stack([rhs(np.eye(7)[:,i],lm,rm,mode) for i in range(7)])
        zz=np.linalg.solve(np.eye(7)-.5*dt*A,(np.eye(7)+.5*dt*A)@z)
        mid=(z+zz)/2;q=mid[3]/L0;v=mid[4]/lm;u=mid[6]/LT if mode=='dynamic' else mid[2]/C[2]/RT
        d=dt*(.07*q*q+rm*v*v+RT*u*u);f=0. if mode=='dynamic' else dt*u
        work=H(z,lm,mode)-H(z,l,mode)+H(zz,l1,mode)-H(zz,lm,mode)
        maxbal=max(maxbal,abs(H(zz,l1,mode)-H(z,l,mode)-work+d));W+=work;D+=d;F+=f;z=zz;l=l1
        maxmass=max(maxmass,abs(np.sum(z[:3])+z[5]+F-m0));maxomit=max(maxomit,abs(H(z,l,mode)-h0+D)/h0)
        if abs(area((k+1)*dt,floor,ramp)-floor)<1e-12:max_low=max(max_low,abs(z[4]/l))
        reverse+=int(v<0)
        if (k+1)%(steps//20)==0:snap(k+1)
    assert maxbal<1e-11 and maxmass<1e-11 and D>=0 and len(trace)==21
    if mode=='dynamic':assert F==0
    else:assert z[5]==z[6]==0
    return dict(floor=floor,ramp=ramp,initial=initial,mode=mode,steps=steps,H0=float(h0),M0=m0,trace=trace,max_step_balance=float(maxbal),max_mass_residual=float(maxmass),max_omitted_wall_work_relative=float(maxomit),max_low_area_flow=float(max_low),reverse_flow_steps=reverse)
for invalid in (0,-.1,1):
    try:area(.3,invalid,.05);raise RuntimeError('invalid area accepted')
    except AssertionError:pass
rows=[run(*q) for q in itertools.product([.1,.35],[.05,.15],[-.2,.2],['dynamic','resistive'],[100,200,400])]
assert len(rows)==48 and max(r['max_omitted_wall_work_relative'] for r in rows)>1e-3
(OUT/'traces.json').write_text(json.dumps({'scope':'NORMALIZED_FINITE_POSITIVE_AREA_GATE_PASSIVE_TERMINAL_ONLY','rows':rows},indent=2)+'\n')
print('48 frozen finite-rate gate and load trials; signed energy/inventory checks passed')
