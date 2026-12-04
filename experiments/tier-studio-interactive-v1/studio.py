"""Native Tk/X11 view of an independent Go two-solid fixture."""
import argparse, hashlib, json, os, subprocess, tkinter as tk
from pathlib import Path
p=argparse.ArgumentParser()
for name in ("engine","state","diag"): p.add_argument("--"+name,required=True)
a=p.parse_args()
statefile,diagfile=Path(a.state),Path(a.diag)
def raw(s): return json.dumps(s,separators=(",",":"),ensure_ascii=False).encode()
def sha(b): return hashlib.sha256(b).hexdigest()
def checked(**req):
    r=json.loads(subprocess.run([a.engine],input=raw(req),capture_output=True,check=True,timeout=5).stdout)
    if not r["ok"] or sha(raw(r["source"]))!=r["digest"]: raise ValueError(r.get("error","digest mismatch"))
    return r
def atomic(path,b):
    tmp=path.with_suffix(path.suffix+".tmp");tmp.write_bytes(b);os.replace(tmp,path)
if statefile.exists():
    original=statefile.read_bytes()
    source=checked(op="inspect",source=json.loads(original))["source"]
    if raw(source)!=original: raise ValueError("noncanonical snapshot")
else:
    source=checked(op="initial")["source"];atomic(statefile,raw(source))
root=tk.Tk()
root.title("Original native 3D interaction witness")
root.geometry("1000x600+30+30");root.configure(bg="#e8edf2")
tk.Label(root,text="Studio interaction study | CPU 3D projection | original fixture",font=("TkDefaultFont",14,"bold"),anchor="w",bg="#e8edf2").pack(fill="x",padx=14,pady=12)
body=tk.Frame(root,bg="#e8edf2");body.pack(fill="both",expand=True,padx=12,pady=6)
canvas=tk.Canvas(body,width=650,height=470,bg="#172432",highlightthickness=1,highlightbackground="#52677b",takefocus=True)
canvas.pack(side="left",fill="both",expand=True)
inspector=tk.Frame(body,width=280,bg="#e8edf2");inspector.pack(side="right",fill="y",padx=12);inspector.pack_propagate(False)
tk.Label(inspector,text="Object inspector",font=("TkDefaultFont",13,"bold"),bg="#e8edf2").pack(anchor="w",pady=8)
selection=tk.StringVar(value="No selection");status=tk.StringVar(value="Ready")
tk.Label(inspector,textvariable=selection,justify="left",anchor="w",bg="#e8edf2",font=("TkDefaultFont",12),wraplength=265).pack(fill="x",pady=8)
tk.Label(inspector,text="Drag selected solid horizontally to preview X translation.\nRight arrow previews +1; Escape cancels.",bg="#e8edf2",justify="left",wraplength=260).pack(anchor="w",pady=12)
commit_button=tk.Button(inspector,text="Commit preview",width=21,takefocus=True);commit_button.pack(anchor="w",pady=6)
cancel_button=tk.Button(inspector,text="Cancel preview",width=21,takefocus=True);cancel_button.pack(anchor="w",pady=6)
tk.Label(inspector,textvariable=status,justify="left",bg="#e8edf2",wraplength=260).pack(fill="x",pady=12)
selected=None;pending=None;delta=None;press_x=None;events=[]
def project(v):
    x,y,z=v
    return (320+32*(x-z),240+16*(x+z)-30*y)
faces=[
    ([(1,-1,-1),(1,-1,1),(1,1,1),(1,1,-1)],"#357bb0","#b87130"),
    ([(-1,-1,1),(-1,1,1),(1,1,1),(1,-1,1)],"#24547e","#8c481f"),
    ([(-1,1,-1),(-1,1,1),(1,1,1),(1,1,-1)],"#74b9ed","#e8a65f")]
def paint():
    canvas.delete("all")
    for x in range(-7,8): canvas.create_line(*project((x,-1,-5)),*project((x,-1,5)),fill="#304456")
    for z in range(-5,6): canvas.create_line(*project((-7,-1,z)),*project((7,-1,z)),fill="#304456")
    boxes=(pending["source"] if pending else source)["objects"]
    polygons=[]
    for b in boxes:
        for corners,c1,c2 in faces:
            verts=[(b["x"]+x,b["y"]+y,b["z"]+z) for x,y,z in corners]
            polygons.append((sum(sum(v) for v in verts)/4,b["id"],verts,c1 if b["id"]=="left" else c2))
    for _,bid,verts,color in sorted(polygons,key=lambda x:x[0]):
        canvas.create_polygon(*[n for v in verts for n in project(v)],fill=color,outline="#f7e28c" if bid==selected else "#121d29",width=2 if bid==selected else 1,tags=("face","obj:"+bid))
    b=next((x for x in boxes if x["id"]==selected),None)
    selection.set(("Selected: "+selected+"\nX = "+str(b["x"])+"\nY = "+str(b["y"])+"  Z = "+str(b["z"])) if b else "No selection")
    commit_button.configure(state="normal" if pending else "disabled")
    cancel_button.configure(state="normal" if pending else "disabled")
    root.update_idletasks()
    def center(w): return [w.winfo_rootx()+w.winfo_width()//2,w.winfo_rooty()+w.winfo_height()//2]
    atomic(diagfile,raw({"selected":selected,"source":source,"digest":sha(raw(source)),"preview":pending,"status":status.get(),"events":events[-24:],"canvas":[canvas.winfo_rootx(),canvas.winfo_rooty(),canvas.winfo_width(),canvas.winfo_height()],"commit":center(commit_button),"cancel":center(cancel_button)}))
def choose(e):
    global selected,press_x
    if pending: return
    selected=None
    for item in reversed(canvas.find_overlapping(e.x,e.y,e.x,e.y)):
        tags=canvas.gettags(item)
        if "face" in tags:
            selected=next(x[4:] for x in tags if x.startswith("obj:"));break
    press_x=e.x if selected else None;canvas.focus_set()
    events.append(["pointer-select",selected,e.x,e.y]);status.set("Selected "+selected if selected else "Nothing selected");paint()
def preview_move(d,via):
    global pending,delta
    if selected is None or d==0: return
    try:
        pending=checked(op="preview",source=source,expected=source["revision"],digest=sha(raw(source)),id=selected,delta=d)
        delta=d;events.append([via,selected,d]);status.set("Preview only; saved source unchanged")
    except ValueError as e: status.set(str(e))
    paint()
def release(e):
    global press_x
    if press_x is not None:
        d=round((e.x-press_x)/32);press_x=None
        if d: preview_move(d,"pointer-drag")
def cancel(event=None):
    global pending,delta
    pending=None;delta=None;events.append(["cancel"]);status.set("Preview cancelled");paint()
def commit():
    global source,pending,delta
    if pending is None: return
    try:
        if statefile.read_bytes()!=raw(source): raise ValueError("saved source changed")
        r=checked(op="commit",source=source,expected=source["revision"],digest=sha(raw(source)),id=selected,delta=delta,proposal=pending["digest"])
        atomic(statefile,raw(r["source"]));source=r["source"];pending=None;delta=None
        events.append(["commit",source["revision"]]);status.set("Committed revision "+str(source["revision"]))
    except ValueError as e: status.set(str(e))
    paint()
commit_button.configure(command=commit);cancel_button.configure(command=cancel)
canvas.bind("<ButtonPress-1>",choose);canvas.bind("<ButtonRelease-1>",release)
root.bind("<Right>",lambda e:preview_move(1,"keyboard-right"));root.bind("<Escape>",cancel)
root.update_idletasks();root.focus_force();paint();root.mainloop()
