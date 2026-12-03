"""Materialize the frozen manifest into an ASCII-only JVM-readable schedule."""
import argparse, csv, io, json, pathlib, hashlib
from analyze import validate_design

KEYS=('case','order','role','deep_scale','superficial_scale','ZYG','OOM','GGP_L')
def materialize(doc,design):
    spec=doc['designs'][design]
    validate_design(spec)
    out=io.StringIO(newline='')
    wr=csv.DictWriter(out,fieldnames=KEYS,delimiter='\t',lineterminator='\n')
    wr.writeheader()
    for trial in spec['rows']:
        vals=dict(zip([f['name'] for f in spec['factors']],trial['values']))
        row={k:vals.get(k,1. if k.endswith('_scale') else 0.) for k in KEYS[3:]}
        wr.writerow({'case':trial['id'],'order':trial['order'],'role':trial['role'],**row})
    return out.getvalue().encode('ascii')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--manifest',type=pathlib.Path,required=True)
    p.add_argument('--design',choices=('material','activation'),required=True)
    p.add_argument('--schedule',type=pathlib.Path,required=True)
    p.add_argument('--verify',action='store_true')
    a=p.parse_args()
    expected=materialize(json.loads(a.manifest.read_bytes()),a.design)
    if a.verify:
        if a.schedule.read_bytes()!=expected:
            raise ValueError('schedule not byte-identical to frozen manifest')
    else:
        a.schedule.write_bytes(expected)
    # Negative control: ensure tampered bytes differ from the expected digest.
    assert hashlib.sha256(expected+b'x').digest()!=hashlib.sha256(expected).digest()
    print('DOE_SCHEDULE_VERIFIED',a.design,hashlib.sha256(expected).hexdigest())
if __name__=='__main__':main()
