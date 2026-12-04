import hashlib,json,math,pathlib,struct,sys,wave,statistics
p=pathlib.Path(sys.argv[1]);r=json.loads((p/'receipt.json').read_text());rows=r['rows'];assert len(rows)==36 and sum(x['heldout'] for x in rows)==12
def read(n,h):
 f=p/(n+'.wav');assert hashlib.sha256(f.read_bytes()).hexdigest()==h
 with wave.open(str(f),'rb') as w:
  assert (w.getnchannels(),w.getsampwidth(),w.getframerate(),w.getnframes())==(1,2,48000,9600)
  a=struct.unpack('<9600h',w.readframes(9600))
 assert max(map(abs,a))<32767
 return a
s=4800;results=[]
for row in rows:
 k=row['id'];f={name:read(k+'-'+name,sha) for name,sha in row['hashes'].items()};a,b=f['old'],f['target'];assert a!=b
 steps=[abs(b[j]-a[j-1]) for j in range(s,s+49)]
 expected={'immediate':s,'offline1ms':s+min(range(49),key=lambda j:(steps[j],j)),'threshold8':s+next((i for i,v in enumerate(steps) if v<=8),48),'threshold32':s+next((i for i,v in enumerate(steps) if v<=32),48),'turn':s+next((i for i in range(1,49) if steps[i]>steps[i-1]),48)}
 assert expected==row['picks'];m={}
 for name,j in expected.items():
  v=f[name];assert v==a[:j]+b[j:]
  m[name]={'switch_step_pcm':abs(v[j]-v[j-1]),'max_adjacent_step_pcm':max(abs(v[i]-v[i-1]) for i in range(s,s+960)),'rms_error_to_target_pcm':math.sqrt(sum((v[i]-b[i])**2 for i in range(s,s+960))/960),'delay_samples':j-s}
 results.append({'id':k,'heldout':row['heldout'],'metrics':m})
summary={}
for group,rs in [('main',[x for x in results if not x['heldout']]),('heldout',[x for x in results if x['heldout']])]:
 summary[group]={}
 for name in ['offline1ms','threshold8','threshold32','turn']:
  k=[x['metrics'][name] for x in rs];ref=[x['metrics']['immediate'] for x in rs]
  summary[group][name]={'cells':len(k),'boundary_improved':sum(a['switch_step_pcm']<b['switch_step_pcm'] for a,b in zip(k,ref)),'boundary_worse':sum(a['switch_step_pcm']>b['switch_step_pcm'] for a,b in zip(k,ref)),'max_adjacent_worse':sum(a['max_adjacent_step_pcm']>b['max_adjacent_step_pcm'] for a,b in zip(k,ref)),'median_delay_ms':statistics.median(x['delay_samples']/48 for x in k),'max_delay_ms':max(x['delay_samples']/48 for x in k),'max_rms_target_error_pcm':max(x['rms_error_to_target_pcm'] for x in k)}
(p/'independent-audit.json').write_text(json.dumps({'summary':summary,'results':results},indent=2)+'\n');print(json.dumps({'scope':r['scope'],'wav_files':len(rows)*7,'summary':summary}))
