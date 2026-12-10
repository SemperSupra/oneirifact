"""Independent continuous pressure/flow coordinates and adaptive DOP853.
The reference shares coefficients but does not use candidate canonical-state midpoint.
"""
import json,math,pathlib,sys,collections,numpy as np
from scipy.integrate import solve_ivp
P=pathlib.Path(sys.argv[1]);doc=json.loads((P/'traces.json').read_text());rows=doc['rows'];assert len(rows)==48
C=np.array([1.,.8,.65]);L0=.6;LB=.4;LT=.3;CT=.7;RT=.6
def area(t,f,r):
    if .2<=t<.2+r:
        w=math.pi*(t-.2)/r
        return 1-(1-f)*(1-math.cos(w))/2,-(1-f)*math.pi*math.sin(w)/(2*r)
    if .2+r<=t<.6:return f,0.
    if .6<=t<.6+r:
        w=math.pi*(t-.6)/r
        return f+(1-f)*(1-math.cos(w))/2,(1-f)*math.pi*math.sin(w)/(2*r)
    return 1.,0.
def ref(f,r,initial,mode):
    def rhs(t,u):
        p=u[:3];q,v,xt,qt=u[3:7];a,da=area(t,f,r);l=LB/a;ld=-LB*da/a**2;rr=.04/a**2
        w=qt if mode=='dynamic' else p[2]/RT
        return np.array([(-q-v)/C[0],q/C[1],(v-w)/C[2],(p[0]-p[1]-.07*q)/L0,(p[0]-p[2]-(rr+ld)*v)/l,w if mode=='dynamic' else 0.,(p[2]-xt/CT-RT*w)/LT if mode=='dynamic' else 0.,-.5*ld*v*v,.07*q*q+rr*v*v+RT*w*w,0. if mode=='dynamic' else w])
    z=np.array([1/C[0],.2/C[1],.35/C[2],.1/L0,initial/LB,0.,0.,0.,0.,0.])
    # Split exactly at coefficient events; evaluate at fixed checkpoints.
    times=sorted(set([i/20 for i in range(21)]+[.2,.2+r,.6,.6+r]));vals={0.:z.copy()}
    for a,b in zip(times,times[1:]):
        sol=solve_ivp(rhs,(a,b),z,method='DOP853',rtol=2e-12,atol=2e-14,max_step=.005);assert sol.success;z=sol.y[:,-1];vals[b]=z.copy()
    return np.array([vals[i/20] for i in range(21)])
def canon(u,a,mode):
    p=u[:3];q,v,xt,qt=u[3:7]
    return np.r_[p*C,q*L0,v*LB/a,xt,qt*LT]
def energy(z,a,mode):
    return .5*(np.sum(z[:3]**2/C)+z[3]**2/L0+z[4]**2/(LB/a)+(z[5]**2/CT+z[6]**2/LT if mode=='dynamic' else 0))
groups=collections.defaultdict(list);max_checkpoint=max_mass=max_work=0.
for x in rows:groups[x['floor'],x['ramp'],x['initial'],x['mode']].append(x)
assert len(groups)==16
summaries=[]
for (f,r,i,mode),group in sorted(groups.items()):
    u=ref(f,r,i,mode);err=[];work=[];low=[];om=[]
    for x in sorted(group,key=lambda v:v['steps']):
        assert len(x['trace'])==21
        state_err=work_err=0.
        for j,s in enumerate(x['trace']):
            t=j/20;a,_=area(t,f,r);assert abs(s['t']-t)<1e-12 and abs(s['area']-a)<1e-12
            z=np.array(s['z']);v=canon(u[j],a,mode)
            state_err=max(state_err,float(np.max(np.abs(z-v))));work_err=max(work_err,abs(s['work']-u[j,7]),abs(s['loss']-u[j,8]))
            h=energy(z,a,mode);assert abs(h-s['H'])<1e-12
            max_checkpoint=max(max_checkpoint,abs(h-x['H0']-s['work']+s['loss']))
            max_mass=max(max_mass,abs(sum(z[:3])+z[5]+s['external_inventory']-x['M0']))
            if mode=='dynamic':assert s['external_inventory']==0
            else:assert z[5]==z[6]==0
        err.append(state_err);work.append(work_err);max_work=max(max_work,work_err);low.append(x['max_low_area_flow']);om.append(x['max_omitted_wall_work_relative'])
    summaries.append(dict(floor=f,ramp=r,initial=i,mode=mode,state_errors=err,work_errors=work,max_low_area_flow=low,omitted_wall_work_relative=om,status='PASS' if err[0]>err[1]>err[2] and work[0]>work[1]>work[2] else 'HELD_REFINEMENT'))
assert max_checkpoint<1e-10 and max_mass<1e-10
summary=dict(scope=doc['scope'],trials=len(rows),groups=len(groups),refinement_holds=sum(s['status']!='PASS' for s in summaries),max_checkpoint_energy_residual=float(max_checkpoint),max_signed_inventory_residual=float(max_mass),max_step_energy_residual=max(x['max_step_balance'] for x in rows),max_omitted_wall_work_relative=max(x['max_omitted_wall_work_relative'] for x in rows),max_low_area_flow=max(x['max_low_area_flow'] for x in rows),cases=summaries,limits=['Positive-area smooth finite gate never closes exactly. Low-area flow is not leak certification. Dynamic sealed compliance and memoryless pressure sink are different ideal boundary hypotheses.','Normalized linear lumped network, prescribed time-dependent inertance/resistance, no calibrated geometry, 3D fluid, radiation, voice or clinical claim.'])
(P/'independent-audit.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary))
