"""Moving reflector retarded-time kinematics, not a pressure/acoustic-energy solver."""
import json,math,pathlib,sys,itertools,struct,wave,hashlib
out=pathlib.Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
C=343.;T0=.01;DURATION=.2
def emission(t,L,v):
 if not all(map(math.isfinite,(t,L,v))) or L<=0 or abs(v)>=C or L+v*t<=0:raise ValueError('invalid moving reflector domain')
 tr=(t-L/C)/(1+v/C);length=L+v*tr;te=tr-length/C
 if length<=0 or te<0 or not te<tr<t:raise ValueError('event outside causal positive length domain')
 assert abs(tr+length/C-t)<1e-14 and abs(te+length/C-tr)<1e-14
 return te
def write(name,rate,x):
 p=out/(name+'.wav');a=[round(v*32767) for v in x];assert max(map(abs,a))<32767
 with wave.open(str(p),'wb') as w:w.setparams((1,2,rate,len(a),'NONE','not compressed'));w.writeframes(struct.pack('<%dh'%len(a),*a))
 return hashlib.sha256(p.read_bytes()).hexdigest()
rows=[]
for i,(v,f,L) in enumerate(itertools.product((-.4,0.,.4),(160.,320.),(.14,.18))):
 for rate in (48000,96000):
  n=round(DURATION*rate);exact=[];static=[];interp=[];max_event=0.
  src=lambda t:.5*math.sin(2*math.pi*f*t+.4)
  for j in range(n):
   t=T0+j/rate;te=emission(t,L,v);k=math.floor(te*rate);a=te*rate-k;assert (k+1)/rate<=t
   exact.append(src(te));static.append(src(t-2*(L+v*t)/C));interp.append((1-a)*src(k/rate)+a*src((k+1)/rate))
   max_event=max(max_event,abs(te-((C-v)*t-2*L)/(C+v)))
  err=lambda x:math.sqrt(sum((a-b)**2 for a,b in zip(exact,x))/n)
  id=f'c{i:02d}-{rate}';files={k:write(id+'-'+k,rate,x) for k,x in [('exact',exact),('static',static),('interp',interp)]}
  rows.append({'id':id,'v_mps':v,'f_hz':f,'initial_length_m':L,'rate':rate,'samples':n,'hashes':files,'analytic_reflected_frequency_hz':f*(C-v)/(C+v),'max_event_map_error_s':max_event,'interp_rms_float':err(interp),'static_rms_float':err(static)})
for a,b in zip(rows[::2],rows[1::2]):assert b['interp_rms_float']<=a['interp_rms_float']*.4+1e-12
for args in ((.1,.17,C),(.1,-.17,0.),(.1,.01,-1.),(.0001,.17,0.),(.1,.17,math.nan)):
 try:emission(*args)
 except ValueError:pass
 else:raise AssertionError(args)
r={'scope':'SYNTHETIC_1D_MOVING_REFLECTOR_KINEMATICS_ONLY','c_mps':C,'t0_s':T0,'duration_s':DURATION,'rows':rows,'negative_controls':5,'limits':['Unit-amplitude reflected sinusoid, retarded travel-time kinematics only. No impedance, moving-wall work, pressure amplitude, feedback, tissue or vocal physiology.']}
(out/'receipt.json').write_text(json.dumps(r,indent=2)+'\n')
