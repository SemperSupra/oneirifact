#!/usr/bin/env python3
"""Immutable, bounded visual-feature batch cache. No labels or executable payloads."""
import hashlib, json, os, re, tempfile
from pathlib import Path
import torch
from safetensors import safe_open
from safetensors.torch import save_file

CAP=256*1024
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
def sha(b):return hashlib.sha256(b).hexdigest()
def image_identity(image):
    return {"size":list(image.size),"mode":image.mode,"sha256":sha(image.tobytes())}
def key_for(identity,images):
    return sha(canonical({"schema":"geometry-feature-cache/v1","encoder":identity,"ordered_images":images}).encode())
def feature_hash(z):
    return sha(z.detach().cpu().contiguous().numpy().tobytes())
def checked_path(root,key):
    if not re.fullmatch(r"[a-f0-9]{64}",key):raise ValueError("invalid feature key")
    if root.is_symlink():raise ValueError("symlink cache root")
    return root/(key+".safetensors")
def validate_visual_shape(shape):
    if type(shape) is not list or len(shape)!=2 or any(type(n) is not int or n<1 for n in shape):raise ValueError("invalid visual shape")
def read_cache(root,key,rows,dim):
    p=checked_path(root,key)
    if not os.path.lexists(p):return None
    if p.is_symlink() or not p.is_file() or not 1<=p.stat().st_size<=CAP:raise ValueError("invalid feature cache file")
    with safe_open(str(p),framework="pt",device="cpu") as f:
        meta=f.metadata() or {}
        if set(f.keys())!={"features"} or meta.get("key")!=key or meta.get("schema")!="geometry-feature-cache/v1":raise ValueError("cache identity mismatch")
        z=f.get_tensor("features")
        shape=json.loads(meta["visual_shape"])
    if z.shape!=(rows,dim) or z.dtype!=torch.float32 or not torch.isfinite(z).all():raise ValueError("invalid cached feature tensor")
    if feature_hash(z)!=meta.get("tensor_sha256"):raise ValueError("feature digest mismatch")
    validate_visual_shape(shape)
    return z,shape
def write_cache(root,key,z,shape):
    validate_visual_shape(shape)
    root.mkdir(parents=True,exist_ok=True)
    dst=checked_path(root,key);z=z.detach().cpu().float().contiguous()
    if z.ndim!=2 or not torch.isfinite(z).all():raise ValueError("bad feature tensor")
    fd,name=tempfile.mkstemp(prefix=".feature-",suffix=".safetensors",dir=root);os.close(fd);p=Path(name)
    try:
        save_file({"features":z},str(p),metadata={"schema":"geometry-feature-cache/v1","key":key,
                  "visual_shape":canonical(shape),"tensor_sha256":feature_hash(z)})
        if p.stat().st_size>CAP:raise ValueError("feature cache byte cap")
        try:os.link(p,dst)
        except FileExistsError:
            old=read_cache(root,key,*z.shape)
            if old is None or old[1]!=shape or not torch.equal(z,old[0]):raise ValueError("competing cache content differs")
        return read_cache(root,key,*z.shape)
    finally:
        p.unlink(missing_ok=True)
