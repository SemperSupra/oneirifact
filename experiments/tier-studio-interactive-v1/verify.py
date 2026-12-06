"""Independent X11 input and screen oracle, no calls to app handlers."""
import ctypes as C, ctypes.util, hashlib, json, os, subprocess, sys, time
from pathlib import Path
from PIL import ImageGrab,ImageChops
out=Path(os.environ["EVIDENCE"]).resolve();out.mkdir(parents=True,exist_ok=True)
engine=str(Path("./engine").resolve());src=out/"saved.json";diag=out/"ui.json";checks=[]
def verify(name,cond):
    if not cond: raise AssertionError(name)
    checks.append(name);print("PASS",name,flush=True)
def wait(pred,timeout=12):
    until=time.monotonic()+timeout
    while time.monotonic()<until:
        try:
            d=json.loads(diag.read_text())
            if pred(d): return d
        except (OSError,ValueError): pass
        time.sleep(.08)
    raise AssertionError("state timeout; "+(diag.read_text() if diag.exists() else "no diagnostic"))
def sha(b): return hashlib.sha256(b).hexdigest()
def call(**req): return json.loads(subprocess.run([engine],input=json.dumps(req).encode(),capture_output=True,check=True,timeout=5).stdout)
x=C.CDLL(ctypes.util.find_library("X11"));xt=C.CDLL(ctypes.util.find_library("Xtst"))
x.XOpenDisplay.argtypes=[C.c_char_p];x.XOpenDisplay.restype=C.c_void_p
display=x.XOpenDisplay(None)
if not display: raise RuntimeError("no actual X display")
x.XSync.argtypes=[C.c_void_p,C.c_int]
x.XStringToKeysym.argtypes=[C.c_char_p];x.XStringToKeysym.restype=C.c_ulong
x.XKeysymToKeycode.argtypes=[C.c_void_p,C.c_ulong];x.XKeysymToKeycode.restype=C.c_ubyte
xt.XTestFakeMotionEvent.argtypes=[C.c_void_p,C.c_int,C.c_int,C.c_int,C.c_ulong]
xt.XTestFakeButtonEvent.argtypes=[C.c_void_p,C.c_uint,C.c_int,C.c_ulong]
xt.XTestFakeKeyEvent.argtypes=[C.c_void_p,C.c_uint,C.c_int,C.c_ulong]
def sync(): x.XSync(display,0);time.sleep(.12)
def motion(px,py):
    if not xt.XTestFakeMotionEvent(display,-1,int(px),int(py),0): raise RuntimeError("motion rejected")
    sync()
def button(down):
    if not xt.XTestFakeButtonEvent(display,1,int(down),0): raise RuntimeError("button rejected")
    sync()
def click(pt): motion(*pt);button(True);button(False)
def key(name):
    code=x.XKeysymToKeycode(display,x.XStringToKeysym(name.encode()))
    if not code: raise RuntimeError("key not available")
    if not xt.XTestFakeKeyEvent(display,code,1,0): raise RuntimeError("keydown rejected")
    sync()
    if not xt.XTestFakeKeyEvent(display,code,0,0): raise RuntimeError("keyup rejected")
    sync()
def capture(name,d):
    time.sleep(.2);image=ImageGrab.grab().convert("RGB");image.save(out/(name+".png"))
    x0,y0,w,h=d["canvas"];return image.crop((x0,y0,x0+w,y0+h))
def changed(a,b): return sum(any(v) for v in ImageChops.difference(a,b).getdata())
def spawn(tag):
    if diag.exists(): diag.unlink()
    log=open(out/(tag+".log"),"w")
    proc=subprocess.Popen([sys.executable,"studio.py","--engine",engine,"--state",str(src),"--diag",str(diag)],stdout=log,stderr=subprocess.STDOUT)
    return proc,log
def stop(proc,log):
    proc.terminate()
    try: proc.wait(timeout=5)
    except subprocess.TimeoutExpired: proc.kill();proc.wait()
    log.close()
proc=log=None
try:
    proc,log=spawn("first");d=wait(lambda v:v["source"]["revision"]==0 and v["canvas"][2]>600)
    original=src.read_bytes();initial=json.loads(original)
    verify("initial exact Go source",sha(original)==d["digest"]==call(op="inspect",source=initial)["digest"])
    ox,oy,_,_=d["canvas"];left=(ox+232,oy+195);right=(ox+424,oy+291)
    click(right);d=wait(lambda v:v["selected"]=="right")
    verify("actual right face pick",d["events"][-1][0:2]==["pointer-select","right"])
    click(left);d=wait(lambda v:v["selected"]=="left")
    verify("actual left face pick",d["events"][-1][0:2]==["pointer-select","left"])
    baseline=capture("before",d)
    motion(*left);button(True);motion(left[0]+64,left[1]);button(False)
    d=wait(lambda v:v["preview"] is not None)
    verify("actual pointer drag +2",d["preview"]["source"]["objects"][0]["x"]==-1 and ["pointer-drag","left",2] in d["events"])
    preview=capture("preview",d)
    verify("actual screen pixels changed",changed(baseline,preview)>300)
    verify("preview leaves canonical bytes unchanged",src.read_bytes()==original and d["digest"]==sha(original))
    click(d["cancel"]);d=wait(lambda v:v["preview"] is None and v["status"]=="Preview cancelled")
    cancelled=capture("cancelled",d)
    verify("cancel restores exact source and screen",src.read_bytes()==original and changed(baseline,cancelled)==0)
    click(left);key("Right");d=wait(lambda v:v["preview"] is not None)
    verify("actual keyboard preview",["keyboard-right","left",1] in d["events"] and d["preview"]["source"]["objects"][0]["x"]==-2)
    key("Escape");d=wait(lambda v:v["preview"] is None and v["status"]=="Preview cancelled")
    verify("actual Escape cancels",src.read_bytes()==original)
    motion(*left);button(True);motion(left[0]+64,left[1]);button(False)
    d=wait(lambda v:v["preview"] is not None);proposal=d["preview"]["digest"]
    click(d["commit"]);d=wait(lambda v:v["source"]["revision"]==1 and v["preview"] is None)
    saved=src.read_bytes();decoded=json.loads(saved)
    oracle=call(op="commit",source=initial,expected=0,digest=sha(original),id="left",delta=2,proposal=proposal)
    verify("actual commit equals independent Go oracle",oracle["ok"] and decoded==oracle["source"] and sha(saved)==oracle["digest"]==d["digest"])
    verify("other stable object unchanged",decoded["objects"][1]==initial["objects"][1])
    capture("committed",d)
    stale=call(op="preview",source=decoded,expected=0,digest=sha(saved),id="left",delta=1)
    wrong=call(op="commit",source=decoded,expected=1,digest=sha(saved),id="left",delta=1,proposal="wrong")
    verify("stale revision denied",not stale["ok"] and stale["error"]=="stale revision")
    verify("wrong proposal denied",not wrong["ok"] and wrong["error"]=="proposal digest mismatch")
    trace=d["events"];stop(proc,log);proc=log=None
    proc,log=spawn("reopen");d=wait(lambda v:v["source"]["revision"]==1)
    capture("reopened",d)
    verify("independent process exact reopen",src.read_bytes()==saved and sha(saved)==d["digest"] and d["source"]==decoded)
    # Exercise the native Commit action after a separate Go writer wins revision 2.
    ox,oy,_,_=d["canvas"]
    click((ox+424,oy+291))
    d=wait(lambda v:v["selected"]=="right")
    key("Right")
    d=wait(lambda v:v["preview"] is not None)
    verify("native preview armed before competing save",src.read_bytes()==saved and d["source"]==decoded)
    proposed=call(op="preview",source=decoded,expected=1,digest=sha(saved),id="left",delta=-1)
    verify("independent writer has a distinct Go proposal",proposed["ok"] and proposed["digest"]!=d["preview"]["digest"])
    winning=call(op="commit",source=decoded,expected=1,digest=sha(saved),id="left",delta=-1,proposal=proposed["digest"])
    verify("independent Go writer produced revision 2",winning["ok"] and winning["source"]["revision"]==2)
    winning_bytes=json.dumps(winning["source"],separators=(",",":"),ensure_ascii=False).encode()
    verify("independent source bytes match Go digest",sha(winning_bytes)==winning["digest"])
    replacement=src.with_suffix(".competing")
    replacement.write_bytes(winning_bytes)
    os.replace(replacement,src)
    click(d["commit"])
    rejected=wait(lambda v:v["status"]=="saved source changed")
    verify("native Commit rejects changed saved source",rejected["source"]==decoded and not any(e==["commit",2] for e in rejected["events"]))
    verify("rejected native Commit preserves exact competing bytes",src.read_bytes()==winning_bytes)
    capture("source-conflict",rejected)
    stop(proc,log);proc=log=None
    proc,log=spawn("winner-reopen")
    reopened=wait(lambda v:v["source"]["revision"]==2)
    verify("fresh native process reopens exact winning revision",src.read_bytes()==winning_bytes and reopened["digest"]==winning["digest"] and reopened["source"]==winning["source"])
    capture("winner-reopened",reopened)
    (out/"receipt.json").write_text(json.dumps({
        "scope":"ORIGINAL_NATIVE_X11_3D_FIXTURE_ONLY","checks":checks,"source_sha256":sha(saved),
        "actual_source":decoded,"observed_events":trace,
        "contention":{"rejection":rejected["status"],"stale_revision":rejected["source"]["revision"],
                      "winner_source":reopened["source"],"winner_sha256":reopened["digest"]},
    },indent=2))
finally:
    if proc is not None: stop(proc,log)
