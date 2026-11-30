"""Independent PNG decode, source correspondence, visual coverage and offline contact sheet."""
import hashlib
import html
import json
import struct
import sys
import zlib
from pathlib import Path

pack,out,head=Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3]
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def paeth(a,b,c):
    p=a+b-c; x=abs(p-a);y=abs(p-b);z=abs(p-c)
    return a if x<=y and x<=z else b if y<=z else c
def decode(raw):
    assert raw[:8]==b"\x89PNG\r\n\x1a\n";pos=8;ids=[];size=None;end=False
    while pos<len(raw):
        n=struct.unpack_from(">I",raw,pos)[0];name=raw[pos+4:pos+8];data=raw[pos+8:pos+8+n]
        assert len(data)==n and pos+12+n<=len(raw)
        assert zlib.crc32(name+data)&0xffffffff==struct.unpack_from(">I",raw,pos+8+n)[0]
        pos+=12+n
        if name==b"IHDR":
            w,h,depth,color,c,f,i=struct.unpack(">IIBBBBB",data);assert (depth,color,c,f,i)==(8,6,0,0,0);size=(w,h)
        elif name==b"IDAT":ids.append(data)
        elif name==b"IEND":end=True;break
    assert end and pos==len(raw) and size==(640,480)
    w,h=size;stride=w*4;buf=zlib.decompress(b"".join(ids));assert len(buf)==h*(stride+1)
    rows=[];prior=bytearray(stride)
    for y in range(h):
        at=y*(stride+1);mode=buf[at];row=bytearray(buf[at+1:at+1+stride]);assert mode<=4
        for x in range(stride):
            a=row[x-4] if x>=4 else 0;b=prior[x];c=prior[x-4] if x>=4 else 0
            pred=(0,a,b,(a+b)//2,paeth(a,b,c))[mode]
            row[x]=(row[x]+pred)&255
        rows.append(row);prior=row
    return rows
def png(w,h,rows):
    def chunk(k,data):return struct.pack(">I",len(data))+k+data+struct.pack(">I",zlib.crc32(k+data)&0xffffffff)
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",w,h,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(b"".join(b"\0"+bytes(x) for x in rows),6))+chunk(b"IEND",b"")
def glb_instances(path):
    raw=path.read_bytes();magic,version,total=struct.unpack_from("<4sII",raw);assert (magic,version,total)==(b"glTF",2,len(raw))
    n,kind=struct.unpack_from("<I4s",raw,12);assert kind==b"JSON"
    doc=json.loads(raw[20:20+n]); result={}
    for node in doc["nodes"]:
        x=node.get("extras",{})
        if "oneirifact_instance_id" in x:
            k=x["oneirifact_instance_id"];assert k not in result and "mesh" in node
            result[k]=(x["oneirifact_definition_hash"],x["oneirifact_source_scene_sha256"])
    return result
def frame_metrics(rows):
    xs=[];ys=[];opaque=white=0
    for y,row in enumerate(rows):
        for x in range(0,len(row),4):
            a=row[x+3]
            if a>10:xs.append(x//4);ys.append(y)
            if a>240:
                opaque+=1
                if min(row[x:x+3])>=248:white+=1
    assert opaque and xs and ys
    bbox=[min(xs),min(ys),max(xs),max(ys)]
    margins=[bbox[0],bbox[1],639-bbox[2],479-bbox[3]]
    assert min(margins)>=16, ("foreground clipped or insufficient margin",bbox,margins)
    return {"bbox":bbox,"margins_px":margins,"opaque_white_fraction":white/opaque}
receipt=json.loads((out/"native-receipt.json").read_bytes());assert receipt["source_commit"]==head
catalog=json.loads((pack/"catalog.json").read_bytes());assert set(receipt["cases"])=={r["id"] for r in catalog["recipes"]}
sheet=[];report={};sections=[];rejected=False;cropping_rejected=False
for case,r in sorted(receipt["cases"].items()):
    model=pack/r["source_model"];assert digest(model)==r["source_glb_sha256"]
    assert glb_instances(model)=={k:(v["definition"],v["scene"]) for k,v in r["source_instances"].items()}
    assert r["native_reopen"]=="PASS"
    images=[]
    for kind,suffix in [("beauty","-beauty.png"),("instance_mask","-instances.png"),("blend",".blend")]:
        p=out/(case+suffix);assert digest(p)==r[kind]["sha256"] and p.stat().st_size==r[kind]["bytes"]
        if kind=="blend":continue
        raw=p.read_bytes()
        if not rejected:
            bad=bytearray(raw);bad[-5]^=1
            try: decode(bytes(bad))
            except (AssertionError,ValueError,struct.error,zlib.error):rejected=True
            else:raise AssertionError("bad PNG accepted")
        images.append(decode(raw))
    metrics=[frame_metrics(rows) for rows in images]
    assert metrics[0]["opaque_white_fraction"]<.04,(case,metrics[0])
    if not cropping_rejected:
        modified=[bytearray(row) for row in images[0]]
        modified[0][3]=255
        try:frame_metrics(modified)
        except AssertionError as e:
            assert "insufficient margin" in str(e);cropping_rejected=True
        else:raise AssertionError("border-touching negative accepted")
    foreground=[];counts={k:0 for k in r["palette_srgb"]}
    palettes=[(k,tuple(v)) for k,v in r["palette_srgb"].items()]
    for i,rows in enumerate(images):
        pix=0
        for row in rows:
            for x in range(0,len(row),4):
                a=row[x+3]
                if a>240:
                    pix+=1
                    if i==1:
                        rgb=tuple(row[x:x+3])
                        best=min(palettes,key=lambda kv:sum((v-w)**2 for v,w in zip(kv[1],rgb)))
                        if sum((v-w)**2 for v,w in zip(best[1],rgb))<=36:counts[best[0]]+=1
        f=pix/(640*480);assert .015<f<.85,(case,i,f);foreground.append(f)
    assert abs(foreground[0]-foreground[1])<.025 and sum(counts.values())>640*480*foreground[1]*.35,(case,foreground,counts)
    report[case]={"foreground_fraction":foreground,"visible_instance_pixels":counts,"unseen_or_occluded":[k for k,v in counts.items() if v==0],"instances":len(counts),"image_metrics":metrics}
    for l,rw in zip(*images):
        row=bytearray()
        for img in (l,rw):
            for x in range(0,len(img),4):
                a=img[x+3];row.extend((img[x+c]*a+27*(255-a))//255 for c in range(3))
        sheet.append(row)
    legend="".join('<li><span style="background:rgb('+','.join(map(str,r["palette_srgb"][k]))+');display:inline-block;width:1em;height:1em"></span> '+html.escape(k)+' — '+str(v)+' visible pixels</li>' for k,v in sorted(counts.items()))
    sections.append('<section><h2>'+html.escape(case.replace("_"," ").title())+'</h2><div class="views"><figure><img src="'+case+'-beauty.png" alt="Native material render"><figcaption>Material render</figcaption></figure><figure><img src="'+case+'-instances.png" alt="Source instance color diagnostic"><figcaption>Source instance IDs</figcaption></figure></div><p><a href="'+case+'.blend">Derived editable Blender scene</a></p><details><summary>Source instance legend and visibility</summary><ul>'+legend+'</ul></details></section>')
assert rejected and cropping_rejected
(out/"contact-sheet.png").write_bytes(png(1280,1440,sheet))
(out/"index.html").write_text('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Oneirifact construction lineage review</title><style>body{font:16px system-ui;margin:1rem auto;max-width:1200px;padding:0 1rem;background:#171b23;color:#f3f4f6}a{color:#9ccfff}section{border-top:1px solid #465060;padding:1rem 0}.views{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:1rem}figure{margin:0}img{width:100%;background:#292e39}summary{cursor:pointer}code{overflow-wrap:anywhere}</style><h1>Construction artifact lineage review</h1><p>Exact public release; paired native CPU renders, visible source instance IDs and derived editable scenes. Zero pixels means unseen or occluded, not missing geometry. Not structural or canonical parametric acceptance.</p><p>Candidate <code>'+head+'</code></p>'+''.join(sections)+'</html>',encoding="utf-8")
(out/"independent-receipt.json").write_text(json.dumps({"status":"PASS_IMAGE_AND_SOURCE_READBACK","source_commit":head,"crc_negative":"PASS","cropping_negative":"PASS","cases":report,"contact_sheet_sha256":digest(out/"contact-sheet.png")},indent=2,sort_keys=True)+"\n")
print(json.dumps(report,indent=2))
