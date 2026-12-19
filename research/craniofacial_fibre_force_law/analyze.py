import csv,json,math,pathlib,collections,sys
base=pathlib.Path(sys.argv[1])
with (base/'BadinJawTongueFaceDemo/materials.tsv').open() as f:
    rows=list(csv.DictReader(f,delimiter='\t'))
assert len(rows)==1804 and len({(r['path'],r['bundle'],r['fibre_index']) for r in rows})==1804
assert len({(r['path'],r['bundle']) for r in rows})==32
counts=collections.Counter();classes=collections.Counter();bundles={}
total=0
for r in rows:
    cls=r['material_class'];status=r['status']
    counts[status]+=1;classes[cls]+=1
    assert math.isfinite(float(r['reference_length_native'])) and float(r['reference_length_native'])>0
    assert math.isfinite(float(r['generic_rest_native']))
    for k in ('opt_length_native','max_length_native','max_force_native'):
        assert r[k]=='NA' or math.isfinite(float(r[k]))
    n=int(r['comparisons']);bad=int(r['nonfinite_comparisons']);total+=n
    assert 0<=bad<=n
    known=cls in ('artisynth.core.materials.ConstantAxialMuscle','artisynth.core.materials.LinearAxialMaterial')
    assert n==(81 if known else 0)
    vals=[float(r[k]) for k in ('max_force_delta','max_dFdl_delta','max_dFdldot_delta','analytic_error')]
    if not known:
        assert status=='HELD_UNREVIEWED_MATERIAL' and vals==[-1.]*4
    else:
        assert all(math.isfinite(x) and x>=0 for x in vals)
        if status=='SOURCE_LAW_REST_INDEPENDENT':
            assert cls.endswith('.ConstantAxialMuscle') and bad==0 and max(vals)<=1e-8
        else: assert status in ('HELD_NONFINITE','HELD_ANALYTIC_MISMATCH','REST_DEPENDENT_OR_UNEXPECTED')
    k=r['path']+'/'+r['bundle'];b=bundles.setdefault(k,{'count':0,'generic_nonpositive':0,'status_counts':{}})
    b['count']+=1;b['generic_nonpositive']+=int(float(r['generic_rest_native'])<=0)
    b['status_counts'][status]=b['status_counts'].get(status,0)+1
report={'scope':'ACTUAL_EFFECTIVE_FIBRE_MATERIAL_LAW_CENSUS','fibres':len(rows),'bundles':len(bundles),'classes':dict(classes),'statuses':dict(counts),'comparisons':total,'generic_nonpositive':sum(float(r['generic_rest_native'])<=0 for r in rows),'bundles_by_class_status':bundles,'screen':'SCOPED_SOURCE_CONSTANT_LAW_PASS' if counts['SOURCE_LAW_REST_INDEPENDENT']==1804 else 'HELD_MIXED_OR_UNREVIEWED','limits':['Source law and finite in-memory parameter grid only. Unsupported classes explicitly held. No anatomy, force calibration or endpoint identity qualification.','No donor coordinates exported; source configuration and geometry unchanged.']}
(base/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
print('FIBRE_FORCE_LAW_AUDIT '+json.dumps(report,sort_keys=True))
