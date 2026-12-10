"""Read-only public source metadata probe. No raw anatomy/model downloads.
Foundry intake remains the authority for acquisition and rights decisions.
"""
import hashlib,json,pathlib,re,sys,urllib.request,urllib.parse
out=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else 'craniofacial-donor-evidence')
out.mkdir(parents=True,exist_ok=True)
API='https://api.github.com'
RAW='https://raw.githubusercontent.com'
def get(url,limit):
    req=urllib.request.Request(url,headers={'User-Agent':'Oneirifact-public-research-metadata-probe','Accept':'application/json, text/plain;q=0.9,*/*;q=0.1'})
    with urllib.request.urlopen(req,timeout=40) as r:
        final=urllib.parse.urlparse(r.geturl())
        assert final.scheme=='https' and final.hostname in {'api.github.com','raw.githubusercontent.com'},final
        data=r.read(limit+1)
        assert len(data)<=limit
        return data
def j(url,limit=8<<20):
    b=get(url,limit)
    return json.loads(b),hashlib.sha256(b).hexdigest()
def sha(b):return hashlib.sha256(b).hexdigest()
report={'schema':'oneirifact.rdte.craniofacial-donor-manifest/v1','scope':'PUBLIC_METADATA_AND_BOUNDED_NOTICE_READ_ONLY','repos':[],'limits':['No raw donor geometry, participant imaging, execution, clinical acceptance or catalog promotion.','Root license does not substitute for subpackage rights/attribution, compatibility or source revision admission.','Tree paths are candidates, not verified anatomical content or complete dependencies.']}
for name in ['artisynth_core','artisynth_models']:
    repo='artisynth/'+name
    meta,meta_hash=j(f'{API}/repos/{repo}',1<<20)
    assert meta['full_name']==repo and not meta['private']
    branch=meta['default_branch']
    commit,commit_hash=j(f'{API}/repos/{repo}/commits/{urllib.parse.quote(branch,safe="")}',2<<20)
    head=commit['sha'];tree=commit['commit']['tree']['sha']
    assert re.fullmatch('[a-f0-9]{40}',head) and re.fullmatch('[a-f0-9]{40}',tree)
    listing,listing_hash=j(f'{API}/repos/{repo}/git/trees/{tree}?recursive=1',16<<20)
    assert listing['sha']==tree and not listing.get('truncated',True),'Incomplete source tree'
    blobs=[x for x in listing['tree'] if x['type']=='blob']
    assert len(blobs)>20 and len({x['path'] for x in blobs})==len(blobs)
    by_path={x['path']:x for x in blobs}
    def read_small(p,limit=131072):
        x=by_path[p]
        assert 0<x['size']<=limit
        b=get(f'{RAW}/{repo}/{head}/{urllib.parse.quote(p,safe="/")}',limit)
        assert len(b)==x['size']
        gitsha=hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
        assert gitsha==x['sha'],'Source blob digest differs'
        return {'path':p,'git_blob_sha1':gitsha,'bytes':len(b),'sha256':sha(b)},b
    base=[]
    for p in ['LICENSE','VERSION','README','README.md','mainModels.txt']:
        if p in by_path:
            d,b=read_small(p);base.append(d)
            if p=='LICENSE':
                # Store publisher notice verbatim as research evidence, not a
                # generated license or grant. This is public licensed material.
                (out/(name+'-LICENSE.txt')).write_bytes(b)
            if p=='VERSION':d['version_text']=b.decode(errors='replace').strip()[:300]
            if p=='mainModels.txt':d['relevant_entries']=[l for l in b.decode(errors='replace').splitlines() if re.search('Face|Tongue|Jaw|Palate|Hyoid',l)][:40]
    roots=['face','jawtongue','dynjaw','tongue3d','dangtongue','palate','articulator','inversedemos']
    selected=[]
    if name=='artisynth_models':
        for x in blobs:
            p=x['path'];low=p.lower()
            if any('/models/'+q+'/' in low for q in roots):
                selected.append({'path':p,'git_blob_sha1':x['sha'],'bytes':x.get('size')})
    else:
        for x in blobs:
            p=x['path'];low=p.lower()
            if any(t in low for t in ['/femmodels/','/mechmodels/','/materials/']) and low.endswith('.java'):
                if re.search(r'(muscle|tet|femmodel|collision|rigidbody|joint)',low):
                    selected.append({'path':p,'git_blob_sha1':x['sha'],'bytes':x.get('size')})
    notices=[]
    for x in selected:
        p=x['path']
        if re.search(r'(^|/)(copyright|license|licence|notice)(\..*)?$',p,re.I) and x['bytes']<=65536:
            d,b=read_small(p,65536);notices.append(d)
    source_classes=[x for x in selected if x['path'].endswith('.java') and re.search(r'(Face|Jaw|Tongue|Palate|Hyoid|Larynx)',x['path'].split('/')[-1])]
    assets=[x for x in selected if re.search(r'\.(obj|stl|ply|vtk|node|ele|inp|mesh|fem|art|txt|xml|json|csv|landmark|am|dat)$',x['path'],re.I) and not re.search(r'(^|/)(copyright|license|notice)(\..*)?$',x['path'],re.I)]
    receipt={'repo':repo,'default_branch':branch,'head':head,'tree':tree,'provider_metadata_sha256':meta_hash,'commit_metadata_sha256':commit_hash,'tree_response_sha256':listing_hash,'tree_blob_count':len(blobs),'tree_complete':True,'root_metadata':base,'subpackage_notice_metadata':notices,'selected_tree_entries':selected,'class_candidates':source_classes,'asset_path_candidates':assets}
    report['repos'].append(receipt)
    print(json.dumps({'repo':repo,'head':head,'tree':tree,'blobs':len(blobs),'candidate_paths':len(selected),'classes':len(source_classes),'asset_paths':len(assets),'notice_paths':len(notices),'root_metadata':base,'class_examples':[x['path'] for x in source_classes[:15]]}))
    if name=='artisynth_models':
        assert source_classes and assets,'No relevant source package inventory'
(out/'receipt.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
