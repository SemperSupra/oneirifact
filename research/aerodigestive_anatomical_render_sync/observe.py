"""Independent decoded pixel-region and audio QA; no source or truth input."""
import hashlib,json,math,pathlib,struct,subprocess,sys
import numpy as np
inp=pathlib.Path(sys.argv[1]);dest=pathlib.Path(sys.argv[2]);W,H,N,S,SR=780,340,100,960,48000
def run(*a):return subprocess.run(a,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=180).stdout
def read(p):
 meta=json.loads(run('ffprobe','-v','error','-show_streams','-of','json',str(p)));v,a=[x for x in meta['streams'] if x['codec_type']=='video'][0],[x for x in meta['streams'] if x['codec_type']=='audio'][0]
 assert v['codec_name']=='ffv1' and a['codec_name']=='pcm_s16le' and v['width']==W and v['height']==H and v['avg_frame_rate']=='50/1' and a['sample_rate']==str(SR)
 raw=run('ffmpeg','-v','error','-threads','1','-i',str(p),'-map','0:v:0','-f','rawvideo','-pix_fmt','rgb24','-threads','1','-')
 pcm=run('ffmpeg','-v','error','-i',str(p),'-map','0:a:0','-ac','1','-ar',str(SR),'-f','s16le','-')
 assert len(raw)==N*W*H*3 and len(pcm)==N*S*2
 fr=np.frombuffer(raw,dtype=np.uint8).reshape(N,H,W,3)
 regions=[fr[:,68:294,x:x+244,:] for x in (12,268,524)]
 unique=[len({hashlib.sha256(z.tobytes()).hexdigest() for z in r}) for r in regions]
 diff=[int(np.count_nonzero(np.any(r!=r[0],axis=3),axis=(1,2)).max()) for r in regions]
 # Compare identically positioned internal raster panels, no meter/text pixels.
 panel_delta=np.count_nonzero(np.any(regions[1]!=regions[2],axis=3),axis=(1,2))
 meter=np.all(fr[:,317,528:728,:]==[50,220,128],axis=2).sum(axis=1);assert np.all(meter%2==0);meter=meter/2
 s=np.frombuffer(pcm,dtype='<i2').astype(float).reshape(N,S);amp=np.sqrt(np.mean(s*s,axis=1))*math.sqrt(2)/130
 def mismatch(lag):
  t=np.zeros(N);idx=np.arange(N)-lag;mask=(idx>=0)&(idx<N);t[mask]=meter[idx[mask]]
  return float(np.sqrt(np.mean((amp-t)**2)))
 lags=[(i,mismatch(i)) for i in range(-5,6)];best=min(lags,key=lambda z:(z[1],abs(z[0]),z[0]));flags=[]
 if diff[0]<10 or unique[0]<3:flags.append('EXTERIOR_RASTER_MOTION_MISSING')
 if diff[2]<10 or unique[2]<3:flags.append('CANDIDATE_RASTER_MOTION_MISSING')
 if int(panel_delta.max())<10:flags.append('INTERNAL_PANELS_IDENTICAL')
 if amp.max()<10:flags.append('AUDIO_MISSING')
 if mismatch(0)>1:flags.append('AV_ENVELOPE_MISMATCH')
 if abs(best[0])>=1 and best[1]<1:flags.append('CLOCK_OFFSET')
 return dict(file=p.name,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),frames=N,audio_samples=N*S,unique_geometry_frames=unique,max_changed_geometry_pixels=diff,max_internal_panel_delta_pixels=int(panel_delta.max()),meter=meter.astype(int).tolist(),audio_meter=amp.tolist(),best_lag_ms=best[0]*20,zero_lag_rms=mismatch(0),best_lag_rms=best[1],flags=flags,status='HOLD' if flags else 'PASS')
rows=[read(p) for p in sorted(inp.glob('*.mkv'))];assert len(rows)==6
dest.write_text(json.dumps(rows,indent=2)+'\n')
