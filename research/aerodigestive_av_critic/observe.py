"""Independent decoded media observer. Receives only a directory of MP4 bytes."""
import json,math,pathlib,sys,subprocess,struct,hashlib
inp=pathlib.Path(sys.argv[1]);dest=pathlib.Path(sys.argv[2])
def run(*a):return subprocess.run(a,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=60).stdout
def segments(mask,step):
 ans=[];start=None
 for i,v in enumerate(mask+[False]):
  if v and start is None:start=i
  if not v and start is not None:ans.append([start*step,i*step]);start=None
 return ans
def observe(p):
 meta=json.loads(run('ffprobe','-v','error','-show_streams','-of','json',str(p)))
 vs=[x for x in meta['streams'] if x['codec_type']=='video'];au=[x for x in meta['streams'] if x['codec_type']=='audio']
 assert len(vs)==len(au)==1;v,a=vs[0],au[0]
 assert v['width']==160 and v['height']==96 and v['avg_frame_rate']=='50/1' and a['sample_rate']=='48000'
 video=run('ffmpeg','-v','error','-threads','1','-i',str(p),'-map','0:v:0','-f','rawvideo','-pix_fmt','rgb24','-threads','1','-')
 framebytes=160*96*3;assert len(video)==100*framebytes
 ext=[];internal=[];hashes=set()
 for i in range(100):
  fr=video[i*framebytes:(i+1)*framebytes];hashes.add(hashlib.sha256(fr).hexdigest())
  def count(x0,x1,chan):
   n=0
   for y in range(10,55):
    for x in range(x0,x1):
     rgb=fr[(y*160+x)*3:(y*160+x)*3+3]
     n+=rgb[chan]>140 and rgb[chan]>max(rgb[(chan+1)%3],rgb[(chan+2)%3])+70
   return n
  ext.append(count(10,70,0)>500);internal.append(count(85,145,1)>500)
 pcm=run('ffmpeg','-v','error','-i',str(p),'-map','0:a:0','-ac','1','-ar','48000','-f','s16le','-t','2','-')
 assert len(pcm)==192000, len(pcm);s=struct.unpack('<96000h',pcm)
 # Fixed 10ms windows, threshold frozen before execution. Actual decoded
 # AAC may smear boundaries; report measured events, not encoder truth.
 mask=[math.sqrt(sum(x*x for x in s[i:i+480])/480)>3500 for i in range(0,len(s),480)]
 e,ii,aa=segments(ext,20),segments(internal,20),segments(mask,10);flags=[]
 if len(e)!=2:flags.append('NO_EXPECTED_VISIBLE_EVENT_STRUCTURE')
 if e!=ii:flags.append('INTERNAL_EXTERNAL_STATE_CONTRADICTION')
 if len(aa)!=2:flags.append('AUDIO_EVENT_STRUCTURE_MISSING')
 offsets=[]
 if len(e)==len(aa)==2:
  offsets=[y[0]-x[0] for x,y in zip(e,aa)]
  if any(abs(y)>10 for y in offsets) or any(abs(y[1]-x[1])>10 for x,y in zip(e,aa)):flags.append('CLOCK_OFFSET')
 return {'file':p.name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'frames':100,'audio_samples':len(s),'distinct_decoded_frames':len(hashes),'visible_windows_ms':e,'internal_windows_ms':ii,'audio_windows_ms':aa,'onset_offsets_ms':offsets,'flags':flags,'status':'HOLD' if flags else 'PASS','scope':'ORIGINAL_SYNTHETIC_REGION_AND_ACOUSTIC_CLOCK_ONLY'}
rows=[observe(p) for p in sorted(inp.glob('*.mp4'))];assert len(rows)==7
dest.write_text(json.dumps(rows,indent=2)+'\n')
