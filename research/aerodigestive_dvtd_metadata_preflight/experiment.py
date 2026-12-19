"""Metadata-only public provider preflight, not dataset acquisition.
No redirects off the provider, authentication, file download, or participant data.
"""
import json,pathlib,sys,urllib.request,urllib.error,urllib.parse,hashlib,re
P=pathlib.Path(sys.argv[1]);P.mkdir(exist_ok=True,parents=True)
BASE='https://api.figshare.com/v2'
calls=[]
class Guard(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        raise urllib.error.HTTPError(req.full_url,code,'redirect held',headers,fp)
opener=urllib.request.build_opener(Guard())
def get(path):
    assert path.startswith('/') and '..' not in path
    url=BASE+path
    req=urllib.request.Request(url,headers={'Accept':'application/json','User-Agent':'Oneirifact-public-research-metadata/1.0'})
    try:
        with opener.open(req,timeout=18) as r:
            assert r.status==200 and urllib.parse.urlparse(r.geturl()).hostname=='api.figshare.com'
            b=r.read(1024*1024+1);assert len(b)<=1024*1024
            d=json.loads(b);calls.append(dict(path=path,status='OK',bytes=len(b),sha256=hashlib.sha256(b).hexdigest()));return d
    except Exception as e:
        calls.append(dict(path=path,status='HELD',error=type(e).__name__,http_status=getattr(e,'code',None)));return None
def record(d):
    if not isinstance(d,dict):return None
    lic=d.get('license') or {}
    return {'id':d.get('id'),'title':d.get('title'),'doi':d.get('doi'),'version':d.get('version'),'license':{k:lic.get(k) for k in ('value','name','url')},'files':[{'id':f.get('id'),'name':f.get('name'),'size':f.get('size'),'computed_md5':f.get('computed_md5'),'supplied_md5':f.get('supplied_md5'),'is_link_only':f.get('is_link_only')} for f in (d.get('files') or [])]}
archive=record(get('/articles/11897187/versions/1'))
collection=get('/collections/4869732/articles?page=1&page_size=100')
listing=[{'id':d.get('id'),'title':d.get('title'),'doi':d.get('doi'),'url_public_api':d.get('url_public_api')} for d in collection] if isinstance(collection,list) else []
# Explicit metadata-only candidate selection, never dereference file links.
# Pick at most four named model records, in deterministic ID order.
candidates=[x for x in listing if isinstance(x['id'],int) and x['id']!=11897187 and isinstance(x['title'],str) and re.search(r'(vocal tract|subject|vowel|sound|model)',x['title'],re.I)]
chosen=[]
for x in sorted(candidates,key=lambda x:x['id'])[:4]:
    d=record(get('/articles/'+str(x['id'])))
    if d:chosen.append(d)
def license_cc0(a):
    if not a:return False
    s=' '.join(str(v) for v in a['license'].values()).lower()
    return 'cc0' in s or 'creativecommons.org/publicdomain/zero/1.0' in s
def pinned(a):
    return bool(a and a['id']==11897187 and a['version']==1 and str(a['doi']).lower()=='10.6084/m9.figshare.11897187.v1' and 'dresden vocal tract dataset' in str(a['title']).lower())
def file_meta(a):
    return bool(a and a['files'] and all(isinstance(f['id'],int) and isinstance(f['size'],int) and f['size']>0 and re.fullmatch(r'[0-9a-f]{32}',str(f['computed_md5'] or f['supplied_md5']),re.I) for f in a['files']))
gate=pinned(archive) and license_cc0(archive) and file_meta(archive)
receipt={'scope':'PUBLIC_DVTD_METADATA_ONLY_NO_DATASET_ACQUISITION','archive':archive,'collection_id':4869732,'collection_listing':listing,'sampled_article_metadata':chosen,'calls':calls,'gate':{'exact_archive_version':pinned(archive),'cc0_metadata':license_cc0(archive),'file_identity_size_md5_metadata':file_meta(archive),'metadata_preflight': 'PASS_METADATA_ONLY' if gate else 'HELD_PRIMARY_METADATA','measured_asset_admission':'HELD_NO_SUBARTIFACT_RIGHTS_AND_UNITS_OR_BYTES_VERIFIED','dataset_payload_downloads':0},'limits':['Provider catalog metadata does not establish subartifact content, participant rights, measurement units, raw digest verification or scientific qualification. No file URLs used for acquisition.','The collection listing is one bounded page; no completeness claim if more records exist. No MRI/audio/model payload, production or release.']}
(P/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps({'scope':receipt['scope'],'gate':receipt['gate'],'archive':archive,'collection_records':len(listing),'sampled_article_metadata':chosen,'calls':calls}))
