import json,math,pathlib,struct,sys,wave,hashlib
p=pathlib.Path(sys.argv[1]);r=json.loads((p/'receipt.json').read_text());assert len(r['rows'])==24
errors=[];bias=[]
for x in r['rows']:
 rate=x['rate'];n=x['samples'];c=r['c_mps'];f=x['f_hz'];v=x['v_mps'];L=x['initial_length_m'];s=r['t0_s'];ratio=(1-v/c)/(1+v/c)
 data={}
 for name,h in x['hashes'].items():
  z=p/(x['id']+'-'+name+'.wav');assert hashlib.sha256(z.read_bytes()).hexdigest()==h
  with wave.open(str(z),'rb') as w:
   assert (w.getframerate(),w.getnchannels(),w.getsampwidth(),w.getnframes())==(rate,1,2,n);data[name]=struct.unpack('<%dh'%n,w.readframes(n))
 phase=lambda t:.5*math.sin(2*math.pi*f*t+.4)
 for j in range(n):
  t=s+j/rate;te=t*ratio-2*L/(c+v);k=math.floor(te*rate);a=te*rate-k
  ref={'exact':phase(te),'static':phase(t-2*(L+v*t)/c),'interp':(1-a)*phase(k/rate)+a*phase((k+1)/rate)}
  for name,y in ref.items():assert abs(data[name][j]-y*32767)<=.500001
 def hz(a):
  z=[i-1+(-a[i-1])/(a[i]-a[i-1]) for i in range(1,len(a)) if a[i-1]<0<=a[i]]
  return (len(z)-1)*rate/(z[-1]-z[0])
 observed=hz(data['exact']);expected=f*ratio;assert abs(observed-expected)<.1
 errors.append(abs(observed-expected));bias.append(abs(hz(data['static'])-expected))
summary={'scope':r['scope'],'cases':len(r['rows']),'wav_files':len(r['rows'])*3,'max_measured_reflected_hz_error':max(errors),'max_static_reflected_hz_error':max(bias),'max_interp_rms_float_by_rate':{str(k):max(x['interp_rms_float'] for x in r['rows'] if x['rate']==k) for k in (48000,96000)},'max_static_rms_float':max(x['static_rms_float'] for x in r['rows']),'negative_controls':r['negative_controls']}
(p/'independent-audit.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary))
