"""Original diagnostic meters driven by actual admitted source aggregates.
Lossless FFV1/PCM; observer receives blinded media only, not source frames/truth.
"""
import json,math,pathlib,sys,subprocess,struct,wave,hashlib,random,shutil
from PIL import Image,ImageDraw,ImageFont
out=pathlib.Path(sys.argv[1]);doc=json.loads((out/'source-frames.json').read_text());frames=doc['frames']
W,H,FPS,SR,N=320,192,50,48000,100;S=SR//FPS
assert len(frames)==N and doc['fps']==FPS
ext=[f['ext_meter'] for f in frames];internal=[f['int_meter'] for f in frames]
assert max(ext)==max(internal)==100 and min(ext)==min(internal)==0
font=ImageFont.load_default()
def run(*a):return subprocess.run(a,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=90).stdout
cases=[('aligned',0,'normal'),('delay40',2,'normal'),('advance40',-2,'normal'),('mute',0,'mute'),('freeze',0,'freeze'),('wrong_internal',0,'wrong_internal'),('clipped',0,'clipped')]
truth=[];blind=out/'blind';blind.mkdir(exist_ok=True)
order=list(cases);random.Random(13467).shuffle(order)
for k,(ident,lag,mode) in enumerate(order):
 raw=out/'temporary.rgb';wav=out/'temporary.wav';name=f'trial-{k:02d}.mkv';media=blind/name
 ve=ext if mode!='freeze' else [ext[0]]*N
 vi=internal if mode not in ('freeze','wrong_internal') else ([internal[0]]*N if mode=='freeze' else internal[10:]+internal[:10])
 audio=[internal[i-lag] if 0<=i-lag<N else 0 for i in range(N)]
 if mode=='mute':audio=[0]*N
 with raw.open('wb') as f:
  for i in range(N):
   im=Image.new('RGB',(W,H),(18,24,32));d=ImageDraw.Draw(im)
   def label(x,y,t,col=(236,240,244)):d.text((x,y),t,font=font,fill=col)
   label(14,8,'ONEIRIFACT  /  source motion diagnostic')
   label(14,25,'Female ventral tongue | public source proxy')
   label(14,45,'External skin RMS')
   d.rectangle((15,61,216,78),fill=(43,49,58))
   if ve[i]:d.rectangle((16,62,15+2*ve[i],77),fill=(239,74,63))
   label(231,62,f'{ve[i]:3d}/100')
   label(14,92,'Internal tongue candidate RMS')
   d.rectangle((15,108,216,125),fill=(43,49,58))
   if vi[i]:d.rectangle((16,109,15+2*vi[i],124),fill=(50,220,128))
   label(231,109,f'{vi[i]:3d}/100')
   label(14,142,f'Frame {i:03d}  |  t={i*20:04d} ms')
   label(14,160,'Audio: displacement sonification, NOT speech',(184,193,204))
   label(14,175,'No anatomical or perceptual acceptance',(184,193,204))
   f.write(im.tobytes())
 samples=[]
 for i,a in enumerate(audio):
  amp=130*a*(6 if mode=='clipped' else 1)
  for j in range(S):
   x=round(amp*math.sin(2*math.pi*400*j/SR));samples.append(max(-32768,min(32767,x)))
 with wave.open(str(wav),'wb') as w:w.setparams((1,2,SR,N*S,'NONE','not compressed'));w.writeframes(struct.pack(f'<{len(samples)}h',*samples))
 run('ffmpeg','-hide_banner','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i',str(raw),'-i',str(wav),'-c:v','ffv1','-level','3','-threads','1','-pix_fmt','bgr0','-c:a','pcm_s16le','-t','2',str(media))
 truth.append({'id':ident,'file':name,'mode':mode,'lag_frames':lag,'sha256':hashlib.sha256(media.read_bytes()).hexdigest(),'external':ve,'internal':vi,'expected':'PASS' if ident=='aligned' else 'HOLD'})
 raw.unlink();wav.unlink()
(out/'withheld-truth.json').write_text(json.dumps(truth,indent=2)+'\n')
# Derived convenient playback copy; observer scores lossless media only.
aligned=next(x for x in truth if x['id']=='aligned')
run('ffmpeg','-hide_banner','-loglevel','error','-y','-i',str(blind/aligned['file']),'-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-c:a','aac','-b:a','128k','-movflags','+faststart',str(out/'aligned-review.mp4'))
