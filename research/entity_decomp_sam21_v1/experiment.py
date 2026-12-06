"""Bounded public synthetic SAM2.1 CPU video candidate vs frozen classical baseline."""
import argparse, hashlib, importlib.util, json, pathlib, random, time, resource
import numpy as np
W,H,T=48,32,8
REV="de431c4043854a71d8101e17995dfe596bf101a5"
SHA="48c14467e5cf9e51870511feb72c89688e82dd74523142c0538b663e193ac2a7"
def save(p,x):p.write_text(json.dumps(x,separators=(',',':'))+'\n')
def load(p):return json.loads(p.read_text())
def generate(root):
    for sub in ['input','oracle']: (root/sub).mkdir(parents=True,exist_ok=True)
    for seed in [36819,79333]:
        rng=random.Random(seed);fac=[(s,o) for s in [0,1] for o in [0,1]];rng.shuffle(fac)
        for k,(same,occ) in enumerate(fac):
            key=f'{seed}-{k}';x,y=np.meshgrid(np.arange(W),np.arange(H))
            plate=np.stack([23+(3*x+y)%32,38+(x+3*y)%29,50+(2*x+2*y)%31],-1)
            rngn=np.random.default_rng(seed+k*17)
            frames=[];truth=[]
            r=5+seed%2
            cy=[10+seed%3,23] if not occ else [16,16]
            anchors=[[10,cy[0]],[34,cy[1]]]
            for t in range(T):
                cx=[10+3*t,34-3*t]
                labels=np.zeros((H,W),np.uint8)
                for i in [0,1]:
                    dx=x-cx[i];dy=y-cy[i]
                    m=(dx*dx+dy*dy<=r*r) if i==0 or same else ((abs(dx)<=r)&(abs(dy)<=r-1))
                    labels[m]=i+1
                if occ and 2<=t<=5:labels[(abs(x-23)<=1)&(abs(y-16)<=8)]=3
                rgb=plate.copy()
                for i,c in enumerate([[183,96,66],[185,99,69] if same else [64,166,194]]):
                    m=labels==i+1; shade=((x-cx[i]+2*(y-cy[i]))%7)-3
                    rgb[m]=np.array(c)+shade[m,None]*2
                rgb[labels==3]=[109,63,160]
                rgb=np.clip(rgb+rngn.integers(-9,10,size=rgb.shape),0,255).astype(np.uint8)
                frames.append(rgb.reshape(-1,3).tolist());truth.append(labels.ravel().tolist())
            save(root/'input'/f'{key}.json',{'w':W,'h':H,'rgb':frames,'clean_plate':plate.reshape(-1,3).tolist(),'prompts':anchors})
            save(root/'oracle'/f'{key}.json',{'factors':[same,occ],'labels':truth})
def acquire(root,modeldir):
    from huggingface_hub import snapshot_download,model_info
    info=model_info("facebook/sam2.1-hiera-tiny",revision=REV)
    assert info.sha==REV and info.card_data.license=="apache-2.0"
    modeldir.mkdir(parents=True,exist_ok=True)
    snapshot_download("facebook/sam2.1-hiera-tiny",revision=REV,local_dir=str(modeldir),allow_patterns=["config.json","preprocessor_config.json","processor_config.json","video_preprocessor_config.json","model.safetensors"],max_workers=2)
    files={}
    for p in modeldir.glob('*'):
        if p.is_file():files[p.name]={'bytes':p.stat().st_size,'sha256':hashlib.file_digest(p.open('rb'),'sha256').hexdigest()}
    assert files['model.safetensors']['sha256']==SHA
    save(root/'model-receipt.json',{'id':info.id,'revision':REV,'license':'apache-2.0','files':files,'approval':'RESEARCH_CANDIDATE_ONLY'})
def infer(root,modeldir,baseline):
    import torch
    from PIL import Image
    from transformers import Sam2VideoModel, Sam2VideoProcessor
    torch.set_num_threads(2);torch.manual_seed(0)
    # Frozen previous comparator, no modification except fixture frame count.
    spec=importlib.util.spec_from_file_location('frozen_classical',baseline);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    assert (m.W,m.H)==(W,H);m.T=T;m.infer(root)
    model=Sam2VideoModel.from_pretrained(str(modeldir),local_files_only=True,use_safetensors=True).to('cpu').eval()
    proc=Sam2VideoProcessor.from_pretrained(str(modeldir),local_files_only=True)
    for p in sorted((root/'input').glob('*.json')):
        d=load(p);frames=[Image.fromarray(np.asarray(f,np.uint8).reshape(H,W,3)) for f in d['rgb']]
        points=d['prompts'];started=time.monotonic();seq={}
        session=proc.init_video_session(video=frames,inference_device='cpu',dtype=torch.float32)
        proc.add_inputs_to_inference_session(inference_session=session,frame_idx=0,obj_ids=[1,2],input_points=[[[points[0]],[points[1]]]],input_labels=[[[1],[1]]])
        with torch.inference_mode():
            # Initialize the prompted first-frame memory before propagation (Transformers 4.57.1 contract).
            model(inference_session=session,frame_idx=0)
            for out in model.propagate_in_video_iterator(session):
                masks=proc.post_process_masks([out.pred_masks],original_sizes=[[H,W]],binarize=False)[0].detach().cpu().numpy().reshape(2,H,W)
                assert np.isfinite(masks).all()
                # Simultaneously positive masks are ambiguous, not forced IDs.
                a,b=masks[0]>0,masks[1]>0
                labels=np.where(a&b,3,np.where(a,1,np.where(b,2,0))).astype(np.uint8)
                seq[int(out.frame_idx)]=labels.ravel().tolist()
        assert sorted(seq)==list(range(T)),sorted(seq)
        z=load(root/'pred'/p.name);z['sam21']=[seq[t] for t in range(T)];save(root/'pred'/p.name,z)
        print(json.dumps({'case':p.stem,'frames':len(seq),'seconds':round(time.monotonic()-started,3),'peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}),flush=True)
def score(root):
    rows=[]
    for p in sorted((root/'oracle').glob('*.json')):
        d=load(p);truth=np.array(d['labels']);pred=load(root/'pred'/p.name)
        assert set(pred)=={'color','color_motion','sam21'}
        for arm,seq in pred.items():
            z=np.asarray(seq);assert z.shape==truth.shape and np.isin(z,[0,1,2,3]).all()
            vals=[]
            for a,b in zip(truth,z):
                for i in (1,2):
                    union=np.count_nonzero((a==i)|(b==i))
                    if union: vals.append(float(np.count_nonzero((a==i)&(b==i))/union))
            fg=np.isin(truth,[1,2])
            rows.append({'case':p.stem,'factors':d['factors'],'arm':arm,'mean_iou':float(np.mean(vals)),'swapped_fraction':float(np.count_nonzero(fg&np.isin(z,[1,2])&(truth!=z))/np.count_nonzero(fg)),'unknown_fraction':float(np.count_nonzero(fg&(z==3))/np.count_nonzero(fg))})
    assert len(rows)==24
    arms=['color','color_motion','sam21']
    summary={a:{'mean_iou':float(np.mean([r['mean_iou'] for r in rows if r['arm']==a])),'hard_iou':float(np.mean([r['mean_iou'] for r in rows if r['arm']==a and r['factors']==[1,1]]))} for a in arms}
    result={'scope':'fresh simple 2D shapes, two first-frame points; classical comparator has an extra known clean plate; no semantic discovery or real-world identity claim','rows':rows,'summary':summary,'hard_gate':{a:v['hard_iou']>=.85 for a,v in summary.items()}}
    save(root/'results.json',result);print(json.dumps({k:v for k,v in result.items() if k!='rows'}),flush=True)
    from PIL import Image,ImageDraw
    p=next(p for p in sorted((root/'oracle').glob('*.json')) if load(p)['factors']==[1,1])
    d=load(root/'input'/p.name);truth=load(p)['labels'];pred=load(root/'pred'/p.name)
    palette=np.array([[30,40,50],[238,90,110],[65,200,190],[225,186,80]],np.uint8)
    panel=Image.new('RGB',(W*5*4,H*4*4+80),'white');draw=ImageDraw.Draw(panel)
    for r,t in enumerate([0,2,4,7]):
        for c,(name,arr) in enumerate([('RGB',d['rgb'][t]),('Truth',truth[t]),('Color',pred['color'][t]),('Motion',pred['color_motion'][t]),('SAM2.1',pred['sam21'][t])]):
            a=np.array(arr,np.uint8);img=Image.fromarray(a.reshape(H,W,3) if c==0 else palette[a].reshape(H,W,3)).resize((W*4,H*4),Image.Resampling.NEAREST)
            xy=(c*W*4,r*(H*4+20));panel.paste(img,(xy[0],xy[1]+20));draw.text(xy,f'{name} t={t}',fill='black')
    panel.save(root/'comparison.png')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['generate','acquire','infer','score']);p.add_argument('root',type=pathlib.Path);p.add_argument('--modeldir',type=pathlib.Path,default=pathlib.Path('model'));p.add_argument('--baseline',type=pathlib.Path,default=pathlib.Path('baseline.py'));a=p.parse_args()
    if a.stage=='acquire':acquire(a.root,a.modeldir)
    elif a.stage=='infer':infer(a.root,a.modeldir,a.baseline)
    else:globals()[a.stage](a.root)
