import os, pathlib, hashlib, json, struct
p=pathlib.Path(os.environ["TD07_OUT"])
r=json.loads((p/"receipt.json").read_text())
b=(p/"render.png").read_bytes()
def check(ok,why):
    if not ok: raise RuntimeError(why)
check(r["source_sha"]==os.environ["TD07_SHA"],"source")
check(r["render_sha256"]==hashlib.sha256(b).hexdigest(),"render digest")
check(r["scene_sha256"]==hashlib.sha256(pathlib.Path(__file__).with_name("scene.py").read_bytes()).hexdigest(),"scene digest")
check(b[:8]==b"\x89PNG\r\n\x1a\n" and struct.unpack(">II",b[16:24])==(320,180),"PNG size")
check((r["engine"],r["device"],r["samples"],r["threads"],r["source_write"])==("CYCLES","CPU",8,2,False),"profile")
check(r["luma_max"]-r["luma_min"]>=0.05,"nonuniform")
print("PASS: actual CPU Cycles render, exact source and output digest, dimensions, profile and nonuniform pixels")
