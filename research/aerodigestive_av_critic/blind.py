import json,pathlib,shutil,sys,random
out=pathlib.Path(sys.argv[1]);dst=out/'blind';dst.mkdir()
t=json.loads((out/'withheld-truth.json').read_text());random.Random(788790).shuffle(t)
for i,r in enumerate(t):
 name='trial-%02d.mp4'%i;shutil.copyfile(out/r['file'],dst/name);r['file']=name
(out/'withheld-truth.json').write_text(json.dumps(t,indent=2)+'\n')
