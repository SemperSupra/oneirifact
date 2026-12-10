"""Independent decoded-media observer using frozen meter layout and audio scale.
Receives only blind encoded MKV bytes; no truth/geometry/activation files.
"""
import json,math,pathlib,sys,subprocess,struct,hashlib
inp=pathlib.Path(sys.argv[1]);dest=pathlib.Path(sys.argv[2])
W,H,FPS,SR,N=320,192,50,48000,100;S=SR//FPS
def run(*a):return subprocess.run(a,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=90).stdout
def read(p):
 meta=json.loads(run('ffprobe','-v','error','-show_streams','-of','json',str(p)))
 vs=[x for x in meta['streams'] if x['codec_type']=='video'];au=[x for x in meta['streams'] if x['codec_type']=='audio']
 assert len(vs)==len(au)==1 and vs[0]['codec_name']=='ffv1' and au[0]['codec_name']=='pcm_s16le'
 assert vs[0]['width']==W and vs[0]['height']==H and vs[0]['avg_frame_rate']=='50/1' and au[0]['sample_rate']==str(SR)
 raw=run('ffmpeg','-v','error','-threads','1','-i',str(p),'-map','0:v:0','-f','rawvideo','-pix_fmt','rgb24','-threads','1','-')
 pcm=run('ffmpeg','-v','error','-i',str(p),'-map','0:a:0','-ac','1','-ar',str(SR),'-f','s16le','-')
 assert len(raw)==N*W*H*3 and len(pcm)==N*S*2
 ext=[];internal=[];hashes=set()
 def meter(frame,y,color):
  matches=[]
  for x in range(16,216):
   k=(y*W+x)*3;matches.append(tuple(frame[k:k+3])==color)
  n=sum(matches);assert n%2==0 and matches==[True]*n+[False]*(200-n)
  return n//2
 for i in range(N):
  frame=raw[i*W*H*3:(i+1)*W*H*3];hashes.add(hashlib.sha256(frame).hexdigest())
  ext.append(meter(frame,70,(239,74,63)));internal.append(meter(frame,117,(50,220,128)))
 s=struct.unpack(f'<{N*S}h',pcm)
 amp=[math.sqrt(sum(v*v for v in s[i*S:(i+1)*S])/S)*math.sqrt(2)/130 for i in range(N)]
 def mismatch(lag):
  return math.sqrt(sum((amp[i]-(internal[i-lag] if 0<=i-lag<N else 0))**2 for i in range(N))/N)
 lags=[(l,mismatch(l)) for l in range(-5,6)];best=min(lags,key=lambda z:(z[1],abs(z[0]),z[0]))
 flags=[]
 if max(ext)-min(ext)<10:flags.append('EXTERIOR_MOTION_MISSING')
 if max(internal)-min(internal)<10:flags.append('INTERNAL_MOTION_MISSING')
 if max(amp)<10:flags.append('AUDIO_MOTION_ENVELOPE_MISSING')
 if any(abs(v)>=32760 for v in s):flags.append('AUDIO_CLIPPING')
 if mismatch(0)>1:flags.append('AV_ENVELOPE_MISMATCH')
 if abs(best[0])>=1 and best[1]<1:flags.append('CLOCK_OFFSET')
 return {'file':p.name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'frames':N,'audio_samples':len(s),'distinct_decoded_frames':len(hashes),'external':ext,'internal':internal,'audio_meter':amp,'zero_lag_rms':mismatch(0),'best_lag_frames':best[0],'best_lag_rms':best[1],'flags':flags,'status':'HOLD' if flags else 'PASS','scope':'LOSSLESS_SOURCE_AGGREGATE_METER_CRITIC_ONLY'}
rows=[read(p) for p in sorted(inp.glob('*.mkv'))];assert len(rows)==7
dest.write_text(json.dumps(rows,indent=2)+'\n')
