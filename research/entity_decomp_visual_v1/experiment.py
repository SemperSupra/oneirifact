"""Original public-safe synthetic visible instance experiment; not semantic model qualification."""
import argparse, json, math, random, pathlib, statistics
W,H,T=48,32,14
def save(p,x): p.write_text(json.dumps(x,separators=(',',':'))+'\n')
def load(p): return json.loads(p.read_text())
def generate(root):
    (root/'input').mkdir(parents=True,exist_ok=True)
    (root/'oracle').mkdir(exist_ok=True)
    for seed in [6181,9137]:
        rng=random.Random(seed)
        factors=[(c,n,o) for c in [0,1] for n in [0,1] for o in [0,1]]
        rng.shuffle(factors)
        for k,(cam,noise,occ) in enumerate(factors):
            name=f'{seed}-{k}'
            bg=[[25+(x*3+y*5)%28,35+(x+y)%23,45+(x*7+y)%25] for y in range(H) for x in range(W)]
            palette=[[190,70,95],[192,76,100] if cam else [65,175,155]]
            frames=[]; truth=[]
            for t in range(T):
                cx=[8+2*t,39-2*t]
                cy=[10 if not occ else 15,23 if not occ else 15]
                rgb=[]; labels=[]
                for j,b in enumerate(bg):
                    x,y=j%W,j//W
                    a=[(x-cx[i])**2+(y-cy[i])**2<=36 for i in range(2)]
                    lab=2 if a[1] else 1 if a[0] else 0
                    # independently moving opaque foreground distractor; not a target
                    if occ and 5<=t<=9 and 22<=x<=25 and 8<=y<=22: lab=3
                    v=palette[lab-1] if lab in (1,2) else [110,95,170] if lab==3 else b
                    rgb.append([max(0,min(255,q+rng.randint(-noise*18,noise*18))) for q in v])
                    labels.append(lab)
                frames.append(rgb);truth.append(labels)
            anchors=[[8,10 if not occ else 15],[39,23 if not occ else 15]]
            save(root/'input'/f'{name}.json',{'w':W,'h':H,'rgb':frames,'clean_plate':bg,'prompts':anchors})
            save(root/'oracle'/f'{name}.json',{'factors':[cam,noise,occ],'labels':truth})
def dist(a,b): return sum((x-y)**2 for x,y in zip(a,b))
def infer(root):
    (root/'pred').mkdir(exist_ok=True)
    for p in sorted((root/'input').glob('*.json')):
        d=load(p);frames=d['rgb']; anchors=d['prompts'];bg=d['clean_plate']
        colors=[frames[0][y*W+x] for x,y in anchors]
        out={}
        for arm in ['color','color_motion']:
            prev=[list(x) for x in anchors];vel=[[0,0],[0,0]];seq=[]
            for t,rgb in enumerate(frames):
                expect=[[prev[i][j]+vel[i][j] for j in range(2)] for i in range(2)]
                labels=[]
                for j,v in enumerate(rgb):
                    x,y=j%W,j//W
                    if dist(v,bg[j])<55**2: labels.append(0);continue
                    costs=[dist(v,c) for c in colors]
                    if min(costs)>100**2: labels.append(3);continue
                    if arm=='color_motion':
                        costs=[costs[i]+48*dist([x,y],expect[i]) for i in range(2)]
                    # abstain on indistinguishable cost or out-of-support foreground
                    if abs(costs[0]-costs[1])<120: labels.append(3);continue
                    best=min(range(2),key=lambda i:costs[i])
                    if arm=='color_motion' and dist([x,y],expect[best])>13**2:
                        labels.append(3);continue
                    labels.append(best+1)
                for i in range(2):
                    pix=[j for j,z in enumerate(labels) if z==i+1]
                    if len(pix)>=10:
                        c=[sum(j%W for j in pix)/len(pix),sum(j//W for j in pix)/len(pix)]
                        vel[i]=[max(-3,min(3,c[z]-prev[i][z])) if t else 0 for z in range(2)]
                        prev[i]=c
                    else: prev[i]=expect[i]
                seq.append(labels)
            out[arm]=seq
        save(root/'pred'/p.name,out)
def score(root):
    rows=[];svg=['<svg xmlns="http://www.w3.org/2000/svg" width="600" height="300" viewBox="0 0 600 300">','<rect width="600" height="300" fill="#fff"/>']
    palette=['#202936','#f46b72','#53bfc0','#e5b553']
    for p in sorted((root/'oracle').glob('*.json')):
        truth=load(p); pred=load(root/'pred'/p.name)
        assert len(truth['labels'])==T
        for arm,seq in pred.items():
            vals=[];swaps=0;miss=0;unknown=0;fg=0
            for y,z in zip(truth['labels'],seq):
                assert len(y)==len(z)==W*H and all(x in [0,1,2,3] for x in z)
                for i in [1,2]:
                    inter=sum(a==b==i for a,b in zip(y,z))
                    union=sum(a==i or b==i for a,b in zip(y,z))
                    if union: vals.append(inter/union)
                    if i in y and i not in z: miss+=1
                swaps+=sum(a in (1,2) and b in (1,2) and a!=b for a,b in zip(y,z))
                unknown+=sum(a in (1,2) and b==3 for a,b in zip(y,z));fg+=sum(a in (1,2) for a in y)
            rows.append({'case':p.stem,'factors':truth['factors'],'arm':arm,'mean_iou':statistics.mean(vals),'mask_count':len(vals),'swapped_pixel_fraction':swaps/fg,'unknown_target_fraction':unknown/fg,'missing_target_frames':miss})
        if truth['factors']==[1,1,1] and len(svg)==2:
            raw=load(root/'input'/p.name)['rgb'];t=7
            for i,(name,arr) in enumerate([('Observed RGB',raw[t]),('Visible truth',truth['labels'][t]),('Color',pred['color'][t]),('Color + motion',pred['color_motion'][t])]):
                x0=10+(i%2)*300;y0=18+(i//2)*145
                svg.append(f'<text x="{x0}" y="{y0}" font-size="12">{name}</text>')
                for j,v in enumerate(arr):
                    col='#%02x%02x%02x'%tuple(v) if i==0 else palette[v]
                    svg.append(f'<rect x="{x0+j%W*4}" y="{y0+5+j//W*4}" width="4" height="4" fill="{col}"/>')
    assert len(rows)==32
    # Score controls: identity mapping, swapped labels, empty target, and unknown distinct from background.
    y=[1,1,0,2,3]; assert sum(a==b==1 for a,b in zip(y,y))==2
    assert sum(a==b==1 for a,b in zip(y,[2,2,0,1,3]))==0
    summary={a:{'mean_iou':statistics.mean(r['mean_iou'] for r in rows if r['arm']==a),
                'hard_iou':statistics.mean(r['mean_iou'] for r in rows if r['arm']==a and r['factors']==[1,1,1])} for a in pred}
    paired=[next(r['mean_iou'] for r in rows if r['case']==c and r['arm']=='color_motion')-next(r['mean_iou'] for r in rows if r['case']==c and r['arm']=='color') for c in sorted({r['case'] for r in rows})]
    result={'scope':'synthetic, clean plate and two initial point prompts; no semantic model or real-media generalization','rows':rows,'summary':summary,'paired_wins_ties_losses':[sum(x>1e-12 for x in paired),sum(abs(x)<=1e-12 for x in paired),sum(x< -1e-12 for x in paired)],'quality_gate':{a:v['hard_iou']>=.85 for a,v in summary.items()}}
    save(root/'results.json',result);(root/'contact-sheet.svg').write_text('\n'.join(svg+['</svg>']));print(json.dumps({k:v for k,v in result.items() if k!='rows'}))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['generate','infer','score']);p.add_argument('root',type=pathlib.Path);a=p.parse_args();globals()[a.stage](a.root)
