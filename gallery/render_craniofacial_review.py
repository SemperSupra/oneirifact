"""Render exact source-derived craniofacial diagnostics, never donor FEM geometry."""
import hashlib, json, math, pathlib, shutil, subprocess, sys
from PIL import Image, ImageDraw, ImageFont
W,H=1080,620
BG=(21,29,39); FG=(232,238,245); MUTED=(160,178,194)
def font(size,bold=False):
    p=pathlib.Path('/usr/share/fonts/truetype/dejavu')/('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf')
    return ImageFont.truetype(str(p),size) if p.is_file() else ImageFont.load_default(size=size)
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def render(frame):
    im=Image.new('RGB',(W,H),BG); d=ImageDraw.Draw(im)
    d.text((24,20),frame['caption'],font=font(21,True),fill=FG)
    d.text((24,49),'Oneirifact  |  Research diagnostic — not a qualified human model',font=font(14),fill=MUTED)
    for k,panel in enumerate(frame['panels']):
        left=20+k*530; top=86; bw=510; bh=490
        d.rounded_rectangle((left,top,left+bw,top+bh),radius=10,fill=(32,43,56),outline=(67,84,100),width=1)
        d.text((left+16,top+12),panel['label'],font=font(15,True),fill=FG)
        cx,cy,cz=panel['center']; scale=min(bw-52,bh-76)/panel['span']; front=panel['front']
        assert front in (-1,1) and scale>0
        projected=[]
        for item in panel['items']:
            raw=item['p'];ix=item['ix'];color=item['rgb'];coords=[]
            assert len(raw)%3==0 and len(ix)%3==0
            for i in range(0,len(raw),3):
                x,y,z=raw[i]-cx,raw[i+1]-cy,raw[i+2]-cz
                if panel['view']=='front': a,b,c=front*x,y,front*z
                else: a,b,c=-front*z,y,x
                coords.append((a,b,c))
            for a,b,c in zip(ix[::3],ix[1::3],ix[2::3]):
                v0,v1,v2=coords[a],coords[b],coords[c]
                u=[v1[i]-v0[i] for i in range(3)];v=[v2[i]-v0[i] for i in range(3)]
                n=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
                length=math.sqrt(sum(t*t for t in n))
                if length<1e-18:continue
                light=abs((n[0]*-.27+n[1]*.34+n[2]*.9)/length)
                shade=.49+.51*min(1.,light)
                rgb=tuple(max(0,min(255,round(t*shade))) for t in color)
                points=[(round(left+bw/2+q[0]*scale,3),round(top+bh/2+16-q[1]*scale,3)) for q in (v0,v1,v2)]
                projected.append(((v0[2]+v1[2]+v2[2])/3,points,rgb))
        assert len(projected)>100
        projected.sort(key=lambda t:t[0])
        for _,points,rgb in projected:d.polygon(points,fill=rgb)
    d.text((24,H-29),'Geometry-only orthographic visualization · fixed view scale within each comparison',font=font(13),fill=MUTED)
    return im
def main():
    source,out=map(pathlib.Path,sys.argv[1:3])
    out.mkdir(parents=True,exist_ok=True)
    data=json.loads((source/'frames.json').read_text())
    evidence=json.loads((source/'source.json').read_text())
    assert len({f['id'] for f in data})==len(data)
    assert len([f for f in data if f['id'].startswith('jaw-frame-')])==49
    products=[];movie=source/'movie';movie.mkdir(exist_ok=True)
    for f in data:
        im=render(f)
        ismovie=f['id'].startswith('jaw-frame-')
        p=(movie if ismovie else out)/(f['id']+'.png')
        im.save(p,compress_level=6)
        if not ismovie:products.append({'file':p.name,'sha256':sha(p),'bytes':p.stat().st_size,'width':W,'height':H,'caption':f['caption']})
    video=out/'jaw-motion.mp4'
    ffmpeg=shutil.which('ffmpeg');ffprobe=shutil.which('ffprobe')
    assert ffmpeg and ffprobe,'Hosted runner ffmpeg and ffprobe required'
    subprocess.run([ffmpeg,'-hide_banner','-loglevel','error','-y','-framerate','16','-i',str(movie/'jaw-frame-%03d.png'),'-c:v','libx264','-preset','fast','-crf','20','-pix_fmt','yuv420p','-movflags','+faststart',str(video)],check=True,timeout=120)
    probe=json.loads(subprocess.check_output([ffprobe,'-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=codec_name,width,height,nb_read_frames,duration','-of','json',str(video)],text=True,timeout=45))['streams'][0]
    assert probe['codec_name']=='h264' and int(probe['nb_read_frames'])==49 and probe['width']==W and probe['height']==H
    assert 3.0<float(probe['duration'])<3.2
    products.append({'file':video.name,'sha256':sha(video),'bytes':video.stat().st_size,'frames':49,'duration_s':float(probe['duration']),'width':W,'height':H,'caption':'Slow-motion visualization of the prescribed source-derived jaw rotation, not physiological timing.'})
    evidence['render']={'method':'Orthographic triangle painter rendering from actual source vertices; not a contact, occlusion or anatomical oracle','products':products,'ffmpeg':subprocess.check_output([ffmpeg,'-version'],text=True).splitlines()[0],'jaw_frame_angles_deg':[f['angle'] for f in data if f['id'].startswith('jaw-frame-')],'attribution':['../anatomy/data/male-attribution.txt','../anatomy/data/female-attribution.txt','https://github.com/makehumancommunity/makehuman/tree/a8bc2d54ff0ac92e78ff71431b1023eda42bf482/makehuman/data/poseunits'],'limits':['Exterior face mask and static partial atlas are independent diagnostic views, not the result of the anatomical FEM simulation.','Jaw rotation uses source-derived geometric cap proxies, not qualified TMJ translation or chewing mechanics. Gingiva is excluded from the display.','No separately restricted ArtiSynth model geometry or individual node data published. Aggregate measured results are separate.']}
    (out/'receipt.json').write_text(json.dumps(evidence,indent=2)+'\n')
    print('CRANIOFACIAL_MEDIA_RENDER_PASS',json.dumps({'stills':len(products)-1,'video_frames':49,'video_duration_s':float(probe['duration']),'products':products}))
if __name__=='__main__':main()
