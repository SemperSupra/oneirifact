"""Actual admitted public mesh projection; ephemeral raw input, no raw mesh artifacts."""
import hashlib,json,math,pathlib,subprocess,sys,struct,wave,random
from PIL import Image,ImageDraw,ImageFont
out=pathlib.Path(sys.argv[1]);scratch=pathlib.Path(sys.argv[2]);geo=json.loads(scratch.read_text());src=json.loads((out/'source-frames.json').read_text())
N=100;FPS=50;SR=48000;S=960;W,H=780,340;PW,PH=244,226;BG=(26,35,46);FG=(232,238,245);MUTED=(166,185,203)
assert len(src['frames'])==len(geo['frames'])==N
def font(size,bold=False):
 p=pathlib.Path('/usr/share/fonts/truetype/dejavu')/('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf')
 return ImageFont.truetype(str(p),size) if p.is_file() else ImageFont.load_default()
F14=font(14);F13=font(13);F12=font(12);F18=font(18,True)
def render(items,cam):
 im=Image.new('RGB',(PW,PH),BG);d=ImageDraw.Draw(im);cx,cy,cz=cam['center'];scale=min(PW-20,PH-20)/cam['span'];front=cam['front'];assert front in (-1,1)
 tri=[];clipped=0
 for p,ix,col in items:
  assert len(p)%3==0 and len(ix)%3==0
  coords=[(-front*(p[i+2]-cz),p[i+1]-cy,p[i]-cx) for i in range(0,len(p),3)]
  xy=[(PW/2+x*scale,PH/2-y*scale) for x,y,z in coords]
  clipped+=sum(not(0<=x<PW and 0<=y<PH) for x,y in xy)
  for ia,ib,ic in zip(ix[::3],ix[1::3],ix[2::3]):
   a,b,c=coords[ia],coords[ib],coords[ic];u=[b[i]-a[i] for i in range(3)];v=[c[i]-a[i] for i in range(3)]
   n=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]);l=math.sqrt(sum(x*x for x in n))
   if l<1e-18:continue
   shade=.48+.52*min(1.,abs((-.27*n[0]+.34*n[1]+.9*n[2])/l))
   tri.append(((a[2]+b[2]+c[2])/3,[xy[ia],xy[ib],xy[ic]],tuple(round(x*shade) for x in col)))
 for _,points,col in sorted(tri,key=lambda t:t[0]):d.polygon(points,fill=col)
 assert len(tri)>100 and clipped==0,('view clipping',clipped)
 return im
idx=geo['indices'];panels=[];color=(185,102,114);bone=(220,202,165)
for f in geo['frames']:
 e=render([(f['head'],idx['head'],(187,168,151))],geo['headCam'])
 a=render([(f['tongue_original'],idx['tongue'],color),(f['palate'],idx['palate'],bone)],geo['oralCam'])
 b=render([(f['tongue_candidate'],idx['tongue'],color),(f['palate'],idx['palate'],bone)],geo['oralCam'])
 panels.append((e,a,b))
assert len(panels)==N
def run(*a):return subprocess.run(a,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=180).stdout
cases=[('aligned',0,'normal'),('delay40',2,'normal'),('advance40',-2,'normal'),('freeze_candidate',0,'freeze'),('wrong_internal',0,'copy_original'),('mute',0,'mute')]
random.Random(98067).shuffle(cases);truth=[];blind=out/'blind';blind.mkdir(exist_ok=True)
meter=[f['int_meter'] for f in src['frames']]
for k,(ident,lag,mode) in enumerate(cases):
 raw=scratch.with_name('temp.rgb');wav=scratch.with_name('temp.wav');name=f'trial-{k:02d}.mkv';media=blind/name
 with raw.open('wb') as f:
  for i,(e,a,b) in enumerate(panels):
   if mode=='freeze':b=panels[0][2]
   if mode=='copy_original':b=a
   im=Image.new('RGB',(W,H),(18,24,32));d=ImageDraw.Draw(im)
   d.text((12,8),'Oneirifact  |  Actual source-derived oral motion diagnostic',font=F18,fill=FG)
   d.text((12,31),'Fixed profile projections • exterior and internal models are not physically coupled',font=F12,fill=MUTED)
   for x,label,im0 in zip((12,268,524),('Exterior head mask','Internal original binding','Internal Gaussian candidate'),(e,a,b)):
    d.text((x,49),label,font=F13,fill=FG);im.paste(im0,(x,68))
   d.text((12,306),f'Frame {i:03d}   t={20*i:04d} ms',font=F12,fill=FG)
   d.text((268,306),'Diagnostic audio: not speech',font=F12,fill=MUTED)
   d.rectangle((526,310,729,323),fill=BG)
   if meter[i]:d.rectangle((528,312,527+2*meter[i],321),fill=(50,220,128))
   d.text((12,324),'Research-only · partial atlas · candidate contact and anatomy unqualified',font=F12,fill=MUTED)
   if ident=='aligned' and i in (0,22,66):im.save(out/f'aligned-frame-{i:03d}.png')
   f.write(im.tobytes())
 audio=[meter[i-lag] if 0<=i-lag<N else 0 for i in range(N)]
 if mode=='mute':audio=[0]*N
 samples=[round(130*a*math.sin(2*math.pi*400*j/SR)) for a in audio for j in range(S)]
 with wave.open(str(wav),'wb') as w:w.setparams((1,2,SR,N*S,'NONE','not compressed'));w.writeframes(struct.pack(f'<{len(samples)}h',*samples))
 run('ffmpeg','-hide_banner','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i',str(raw),'-i',str(wav),'-c:v','ffv1','-level','3','-threads','1','-pix_fmt','bgr0','-c:a','pcm_s16le','-t','2',str(media))
 truth.append({'id':ident,'file':name,'mode':mode,'lag_frames':lag,'sha256':hashlib.sha256(media.read_bytes()).hexdigest(),'expected':'PASS' if ident=='aligned' else 'HOLD'})
 raw.unlink();wav.unlink()
(out/'withheld-truth.json').write_text(json.dumps(truth,indent=2)+'\n')
aligned=next(x for x in truth if x['id']=='aligned')
run('ffmpeg','-hide_banner','-loglevel','error','-y','-i',str(blind/aligned['file']),'-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-c:a','aac','-b:a','128k','-movflags','+faststart',str(out/'aligned-review.mp4'))
