import hashlib,json,pathlib,sys
r=pathlib.Path(sys.argv[1]);p=r/"manifest.json"
assert not p.exists()
p.write_text(json.dumps({str(f.relative_to(r)):{"bytes":f.stat().st_size,"sha256":hashlib.sha256(f.read_bytes()).hexdigest()} for f in sorted(r.rglob("*")) if f.is_file()},sort_keys=True)+"\n")
