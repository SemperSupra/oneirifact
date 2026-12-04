import hashlib,json,math,pathlib,struct,sys,wave
p=pathlib.Path(sys.argv[1]);r=json.loads((p/'receipt.json').read_text());rows=r['rows'];assert len(rows)==18
def read(n,h):
 f=p/(n+'.wav');assert hashlib.sha256(f.read_bytes()).hexdigest()==h
 with wave.open(str(f),'rb') as w:
  assert (w.getnchannels(),w.getsampwidth(),w.getframerate(),w.getnframes())==(1,2,48000,9600)
  a=struct.unpack('<9600h',w.readframes(9600))
 assert max(map(abs,a))<32767
 return a
results=[]
def stats(x,target):
 z=4800;end=z+960
 return {'boundary_step_pcm':abs(x[z]-x[z-1]),'max_adjacent_step_pcm':max(abs(x[i]-x[i-1]) for i in range(z,end)),'rms_error_to_warm_target_pcm':math.sqrt(sum((x[i]-target[i])**2 for i in range(z,end))/960)}
for a in rows:
 k=a['prefix'];ms=a['fade_ms'];n=ms*48
 old=read(k+'-old',a['old_sha']);target=read(k+'-target',a['target_sha']);reset=read(k+'-reset',a['reset_sha']);hard=read(k+'-hard',a['hard_sha']);fade=read(k+'-fade'+str(ms),a['fade_sha'])
 assert hard==old[:4800]+target[4800:] and reset[:4800]==old[:4800] and fade[:4800]==old[:4800] and fade[4800+n:]==target[4800+n:]
 for i in range(4800,4800+n):
  w=.5-.5*math.cos(math.pi*(i-4800)/n);assert abs(fade[i]-((1-w)*old[i]+w*target[i]))<=1.00001
 results.append({**a,'warm_hard':stats(hard,target),'reset':stats(reset,target),'crossfade':stats(fade,target)})
summary={'cells':len(results),'unique_length_frequency_pairs':len({x['prefix'] for x in results}),'nonzero_fade_cells':sum(x['fade_ms']>0 for x in results),'fade_boundary_improved_vs_hard':sum(x['fade_ms']>0 and x['crossfade']['boundary_step_pcm']<x['warm_hard']['boundary_step_pcm'] for x in results),'fade_boundary_worse_vs_hard':sum(x['fade_ms']>0 and x['crossfade']['boundary_step_pcm']>x['warm_hard']['boundary_step_pcm'] for x in results),'fade_max_step_improved_vs_hard':sum(x['fade_ms']>0 and x['crossfade']['max_adjacent_step_pcm']<x['warm_hard']['max_adjacent_step_pcm'] for x in results),'fade_max_step_worse_vs_hard':sum(x['fade_ms']>0 and x['crossfade']['max_adjacent_step_pcm']>x['warm_hard']['max_adjacent_step_pcm'] for x in results),'max_reset_rms_error_pcm':max(x['reset']['rms_error_to_warm_target_pcm'] for x in results),'max_fade_rms_error_pcm':max(x['crossfade']['rms_error_to_warm_target_pcm'] for x in results)}
(p/'independent-audit.json').write_text(json.dumps({'summary':summary,'rows':results},indent=2)+'\n')
print(json.dumps({'scope':r['scope'],**summary}))
