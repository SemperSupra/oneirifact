"""Pinned source-only inspection; no anatomy assets hydrated or redistributed."""
import hashlib,json,pathlib,re,sys,urllib.request,urllib.parse
out=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else 'artisynth-dependency-evidence')
out.mkdir(parents=True,exist_ok=True)
REPO='artisynth/artisynth_models'
HEAD='e37be3f1b4831f347c055cbf7124b6bd57414f98'
TREE='e4a5b65a6a2cc14cc843aa44ad1bb2f21e265aed'
def get(url,limit):
    req=urllib.request.Request(url,headers={'User-Agent':'Oneirifact-bounded-public-code-audit'})
    with urllib.request.urlopen(req,timeout=30) as f:
        assert urllib.parse.urlparse(f.geturl()).hostname in {'api.github.com','raw.githubusercontent.com'}
        b=f.read(limit+1);assert len(b)<=limit
    return b
def sha(b):return hashlib.sha256(b).hexdigest()
raw=get('https://api.github.com/repos/'+REPO+'/git/trees/'+TREE+'?recursive=1',16<<20)
tree=json.loads(raw);assert tree['sha']==TREE and not tree.get('truncated',True)
blobs={x['path']:x for x in tree['tree'] if x['type']=='blob'}
def read(p):
    x=blobs[p];assert 0<x['size']<=1<<20
    b=get('https://raw.githubusercontent.com/'+REPO+'/'+HEAD+'/'+urllib.parse.quote(p,safe='/'),1<<20)
    assert len(b)==x['size'] and hashlib.sha1(('blob %s\0'%len(b)).encode()+b).hexdigest()==x['sha']
    return b
lic=read('LICENSE');assert sha(lic)=='cf8c3cf168bb2661cf51ca26159e2203e2e7d0158ec20d17409abb565a3f8294'
roots=['src/artisynth/models/face/BadinJawTongueFaceDemo.java','src/artisynth/models/face/BadinFemMuscleFaceDemo.java','src/artisynth/models/jawTongue/JawHyoidFemMuscleTongue.java']
names={}
for p in blobs:
    if p.startswith('src/artisynth/models/') and p.endswith('.java'):names.setdefault(pathlib.PurePosixPath(p).stem,[]).append(p)
for p in roots:assert p in blobs,p
queue=list(roots);seen={};unresolved=set();asset_refs=set();edges=[]
while queue and len(seen)<32:
    p=queue.pop(0)
    if p in seen:continue
    b=read(p);s=b.decode('utf-8',errors='replace')
    deps=set()
    # Candidate syntactic edges only: explicit imports, inheritance and named
    # constructors. Reflection, wildcard imports and dynamic path construction
    # remain unresolved; do not call this transitive dependency closure.
    for q in re.findall(r'\bimport\s+(artisynth\.models\.[\w.]+)\s*;',s):
        v='src/'+q.replace('.','/')+'.java'
        if v in blobs:deps.add(v)
        else:unresolved.add(q)
    for cls in re.findall(r'\b(?:extends|new)\s+([A-Z]\w*)',s):
        choices=names.get(cls,[])
        if len(choices)==1:deps.add(choices[0])
        elif len(choices)>1:unresolved.add(cls)
    literals=re.findall(r'"([^"\n]{1,240})"',s)
    candidate_files=[]
    for lit in literals:
        if not re.search(r'\.(obj|stl|ply|vtk|node|ele|inp|mesh|fem|art|txt|xml|json|csv|landmark|am|dat)$',lit,re.I):continue
        hits=[q for q in blobs if q.endswith('/'+lit) or q==lit]
        asset_refs.add(lit)
        candidate_files.append({'literal':lit,'path_matches':hits[:30],'match_count':len(hits)})
    header=s[:min(6000,len(s))]
    notice=[l.strip() for l in header.splitlines() if re.search(r'copyright|licen[cs]e|permission|citation|author|all rights|provided by',l,re.I)]
    seen[p]={'path':p,'blob_sha1':blobs[p]['sha'],'sha256':sha(b),'bytes':len(b),'notice_header_lines':notice[:25],'candidate_dependencies':sorted(deps),'asset_literals':candidate_files}
    for d in sorted(deps):
        edges.append([p,d])
        if d not in seen and d not in queue:queue.append(d)
notices=[p for p in blobs if re.search(r'(^|/)(license|licence|copyright|notice|readme|citation|authors)([^/]*)(\.[^/]+)?$',p,re.I)]
report={'schema':'oneirifact.rdte.artisynth-source-dependencies/v1','scope':'SOURCE_ONLY_BOUNDED_STATIC_CANDIDATES','repo':REPO,'head':HEAD,'tree':TREE,'tree_sha256':sha(raw),'root_license_sha256':sha(lic),'roots':roots,'inspected':list(seen.values()),'edges':edges,'unresolved_explicit_names':sorted(unresolved),'remaining_queue':queue,'all_tree_notice_candidates':notices,'asset_literal_count':len(asset_refs),'rights':'REVIEW_REQUIRED_MODEL_SPECIFIC_CITATIONS_AND_DATA','limits':['No raw model assets loaded; no execution or confirmed dependency closure.','Static literals and named classes do not resolve dynamic code paths, resource construction or transitive libraries.','Root license and source headers are evidence, not an admission decision.']}
(out/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({'scope':report['scope'],'sources':len(seen),'edges':len(edges),'asset_literals':len(asset_refs),'resolved_asset_literal_occurrences':sum(bool(a['match_count']) for v in seen.values() for a in v['asset_literals']),'unresolved_asset_literal_occurrences':sum(not a['match_count'] for v in seen.values() for a in v['asset_literals']),'notice_paths':len(notices),'headers_with_notice':sum(bool(v['notice_header_lines']) for v in seen.values()),'remaining_queue':len(queue),'unresolved_names':sorted(unresolved),'rights':report['rights']}))
