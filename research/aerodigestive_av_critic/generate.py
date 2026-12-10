"""Original schematic AV fixture generator, actual H264/AAC encoding.
Truth is withheld from observer; no human or anatomical claim."""
import json,math,pathlib,sys,subprocess,struct,wave,hashlib
out=pathlib.Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
W,H,FPS,SR,SECONDS=160,96,50,48000,2
intervals=[(12,28),(48,64)]
def active(f):return any(a<=f<b for a,b in intervals)
def run(*a):return subprocess.run(a,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=60).stdout
cases=[('aligned',0,'normal'),('shift20',20,'normal'),('shift40',40,'normal'),('shift80',80,'normal'),('mute',0,'mute'),('flicker',0,'flicker'),('wrong_internal',0,'internal')]
truth=[]
for ident,shift,mode in cases:
 raw=out/(ident+'.rgb');wav=out/(ident+'.wav');mp4=out/(ident+'.mp4')
 with raw.open('wb') as f:
  for i in range(SECONDS*FPS):
   frame=bytearray(W*H*3)
   def rect(x0,y0,x1,y1,color):
    for y in range(y0,y1):
     j=(y*W+x0)*3;frame[j:j+3*(x1-x0)]=bytes(color)*(x1-x0)
   # Two separate high-contrast procedural indicators, not organ images.
   if mode!='flicker' and active(i):rect(15,18,62,46,(235,20,20))
   if mode!='flicker' and active(i) and mode!='internal':rect(90,18,140,46,(20,235,20))
   if mode=='flicker':rect(0,0,2,2,(i*2,0,255-i*2))
   f.write(frame)
 shiftSamples=shift*SR//1000
 samples=[]
 for i in range(SR*SECONDS):
  a=i-shiftSamples
  value=0
  if mode!='mute' and any(x*SR//FPS<=a<y*SR//FPS for x,y in intervals):value=round(13000*math.sin(2*math.pi*400*i/SR))
  samples.append(value)
 with wave.open(str(wav),'wb') as w:w.setparams((1,2,SR,len(samples),'NONE','not compressed'));w.writeframes(struct.pack('<%dh'%len(samples),*samples))
 run('ffmpeg','-hide_banner','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i',str(raw),'-i',str(wav),'-c:v','libx264','-threads','1','-bf','0','-pix_fmt','yuv420p','-c:a','aac','-b:a','128k','-t','2',str(mp4))
 raw.unlink()
 truth.append({'id':ident,'file':mp4.name,'sha256':hashlib.sha256(mp4.read_bytes()).hexdigest(),'shift_ms':shift,'mode':mode,'expected':'PASS' if ident=='aligned' else 'HOLD','external_intervals_frames':intervals if mode!='flicker' else []})
(out/'withheld-truth.json').write_text(json.dumps(truth,indent=2)+'\n')
