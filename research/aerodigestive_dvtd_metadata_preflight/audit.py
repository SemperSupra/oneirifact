import json,pathlib,re,sys
p=pathlib.Path(sys.argv[1]);r=json.loads((p/'receipt.json').read_text());g=r['gate'];a=r['archive']
assert g['dataset_payload_downloads']==0
assert all(x['path'].startswith(('/articles/','/collections/')) for x in r['calls'])
assert len(r['calls'])<=6
assert all('download_url' not in f for d in ([a] if a else [])+r['sampled_article_metadata'] for f in d['files'])
if g['metadata_preflight']=='PASS_METADATA_ONLY':
 assert a['id']==11897187 and a['version']==1 and a['doi'].lower()=='10.6084/m9.figshare.11897187.v1'
 assert g['exact_archive_version'] and g['cc0_metadata'] and g['file_identity_size_md5_metadata']
 assert a['files'] and all(f['size']>0 and re.fullmatch('[a-fA-F0-9]{32}',f['computed_md5'] or f['supplied_md5']) for f in a['files'])
else:assert g['metadata_preflight']=='HELD_PRIMARY_METADATA'
assert g['measured_asset_admission'].startswith('HELD')
(p/'independent-audit.json').write_text(json.dumps({'scope':r['scope'],'gate':g,'calls':len(r['calls']),'collection_records':len(r['collection_listing'])},indent=2)+'\n')
