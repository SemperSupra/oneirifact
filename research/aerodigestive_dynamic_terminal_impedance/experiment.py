"""Normalized passive series R-L-C acoustic terminal. Not calibrated radiation."""
import cmath,itertools,json,math,pathlib,sys
OUT=pathlib.Path(sys.argv[1]);OUT.mkdir(parents=True,exist_ok=True)
def valid(R,L,C,w):return all(math.isfinite(x) and x>0 for x in (R,L,C,w))
def energy(x,y,L,C):return .5*(x*x/C+y*y/L)
def admittance(R,L,C,w):assert valid(R,L,C,w);return 1/complex(R,w*L-1/(w*C))
def run(R,L,C,w,n,initial):
 assert valid(R,L,C,w);T=2*math.pi/w;dt=T/n;Y=admittance(R,L,C,w)
 x=(Y/complex(0,w)).real if initial=='steady' else 0.;y=L*Y.real if initial=='steady' else 0.
 H0=energy(x,y,L,C);work=loss=0.;bal=0.;storage_omitted=0.;trace=[];last=[]
 def snap(k):return dict(k=k,t=k*dt,x=x,y=y,H=energy(x,y,L,C),work=work,loss=loss)
 trace.append(snap(0))
 for k in range(4*n):
  # midpoint equations, solve for midpoint flow and endpoint storage.
  pm=math.cos(w*(k+.5)*dt);q=(y+.5*dt*(pm-x/C))/(L+.5*dt*R+.25*dt*dt/C)
  xx=x+dt*q;yy=2*L*q-y
  d=dt*R*q*q;W=dt*pm*q
  h=energy(xx,yy,L,C);bal=max(bal,abs(h-energy(x,y,L,C)-W+d))
  work+=W;loss+=d;x,y=xx,yy
  storage_omitted=max(storage_omitted,abs(work-loss))
  if (k+1)%(n//4)==0:trace.append(snap(k+1))
  if k+1>3*n:last.append((k+1,y/L))
 assert len(last)==n and len(trace)==17 and bal<1e-10 and loss>=0
 qhat=2/n*sum(q*cmath.exp(-1j*2*math.pi*k/n) for k,q in last)
 return dict(R=R,L=L,C=C,w=w,n=n,initial=initial,H0=H0,trace=trace,last_period=last,measured_qhat=[qhat.real,qhat.imag],max_step_balance=bal,storage_omitted_abs=storage_omitted,final_balance=abs(energy(x,y,L,C)-H0-work+loss))
for bad in [(-1,1,1,1),(1,0,1,1),(1,1,-1,1),(1,1,1,0)]:
 assert not valid(*bad)
rows=[run(*v) for v in itertools.product([.25,1.],[.2,.8],[.5,1.5],[1.,3.,7.],[32,64,128],['steady','zero'])]
assert len(rows)==144
(OUT/'traces.json').write_text(json.dumps({'scope':'NORMALIZED_PASSIVE_DYNAMIC_TERMINAL_IMPEDANCE_ONLY','rows':rows},indent=2)+'\n');print('144 frozen pressure-driven passive terminal trials complete')
