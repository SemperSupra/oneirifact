import csv,json,math,pathlib
base=pathlib.Path('audit-evidence');p=base/'BadinJawTongueFaceDemo'
def read(n):
    with (p/(n+'.tsv')).open() as f:return list(csv.DictReader(f,delimiter='\t'))
summ,bundles,types=map(read,['summary','bundles','endpoint-types'])
assert [int(x['reload']) for x in summ]==list(range(4))
assert len(bundles)==128
for s in summ:
    k=s['reload'];b=[x for x in bundles if x['reload']==k];t=[x for x in types if x['reload']==k]
    assert len(b)==32 and len({(x['path'],x['bundle']) for x in b})==32
    assert int(s['fibres'])==sum(int(x['fibres']) for x in b)==1804
    assert int(s['endpoint_occurrences'])==3608
    assert int(s['distinct_points'])==int(s['resolved_distinct_points'])+int(s['unknown_distinct_points'])==sum(int(x['distinct_points']) for x in t)
    assert int(s['canonical_keys'])<=int(s['resolved_distinct_points'])
    assert int(s['ambiguous_distinct_points'])>=2*int(s['ambiguous_keys'])
    for n in ('raw_path_changed_fibres','canonical_changed_fibres','resolved_fibres','ambiguous_fibres'):
        assert int(s[n])==sum(int(x[n]) for x in b)
    for x in b:
        assert 0<=int(x['canonical_changed_fibres'])<=int(x['resolved_fibres'])<=int(x['fibres'])
        assert 0<=int(x['ambiguous_fibres'])<=int(x['fibres'])
    for n in ('max_reset_error','max_attachment_reconstruction_error'):
        assert math.isfinite(float(s[n])) and float(s[n])>=0 and abs(float(s[n])-max(float(x[n]) for x in b))<1e-10
    if k=='0':assert int(s['raw_path_changed_fibres'])==int(s['canonical_changed_fibres'])==0
screen='SCOPED_TYPED_PROVENANCE_SCREEN_PASS' if all(int(s['unknown_distinct_points'])==int(s['ambiguous_keys'])==int(s['canonical_changed_fibres'])==0 and int(s['resolved_fibres'])==1804 and float(s['max_reset_error'])<1e-7 and float(s['max_attachment_reconstruction_error'])<=1e-6 for s in summ) else 'HELD_UNKNOWN_AMBIGUOUS_OR_CHANGED'
report={'scope':'ACTUAL_ORDERED_TYPED_MECHANICAL_ENDPOINT_PROVENANCE_RELOAD','screen':screen,'reloads':summ,'endpoint_types':types,'limits':['Canonical keys include source FEM node number and quantized rest coordinate or typed attachment weights/rigid local coordinates. Distinct co-located points with same provenance remain ambiguous.','Four actual model reloads, not anatomical insertion, clinical force or motion qualification. No donor coordinates, weights, keys or geometry exported.']}
(base/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
print('FIBRE_PROVENANCE_AUDIT '+json.dumps(report,sort_keys=True))
