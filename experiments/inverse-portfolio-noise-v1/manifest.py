"""Write custody manifest only after experiment and log writer exit."""
import hashlib,json,pathlib,sys
root=pathlib.Path(sys.argv[1])
p=root/"manifest.json"
assert not p.exists()
m={str(f.relative_to(root)):{"bytes":f.stat().st_size,"sha256":hashlib.sha256(f.read_bytes()).hexdigest()} for f in sorted(root.rglob("*")) if f.is_file()}
p.write_text(json.dumps(m,sort_keys=True,separators=(",",":"))+"\n")
