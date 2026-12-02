#!/usr/bin/env python3
"""Dependency-free transactional conversion regression controls."""
import concurrent.futures, hashlib, json, shutil, struct, tempfile, threading, unittest, zlib
from pathlib import Path
from local_run import canonical, export_mlx, publish_new_directory

def digest(b):return hashlib.sha256(b).hexdigest()
def png(value):
    def chunk(name,b):
        return struct.pack(">I",len(b))+name+b+struct.pack(">I",zlib.crc32(name+b)&0xffffffff)
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",1,1,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(bytes((0,value,0,0))))+chunk(b"IEND",b"")
def fixture(root):
    root.mkdir();(root/"images").mkdir()
    m={"schema":"primitive-program/v1","files":{},"splits":{}}
    for split,i in zip(("train","valid","test"),(1,2,3)):
        t={"schema":"primitive-program/v1","op":"box","origin":[i,1,1],"size":[4,4,4]}
        ident=digest(canonical(t).encode());rel="images/"+ident+".png";image=png(i)
        (root/rel).write_bytes(image)
        row={"id":ident,"image":rel,"image_sha256":digest(image),"prompt":"fixture", "target":t}
        b=(canonical(row)+"\n").encode();name=split+".jsonl";(root/name).write_bytes(b)
        m["files"][name]=digest(b);m["splits"][split]={"count":1,"program_sha256":digest(canonical([[0,i,1,1,4,4,4]]).encode())}
    (root/"manifest.json").write_text(json.dumps(m),encoding="utf-8")
def contents(root):return {p.relative_to(root).as_posix():digest(p.read_bytes()) for p in root.rglob("*") if p.is_file()}
class AtomicTranslation(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.data=self.root/"data";fixture(self.data)
    def tearDown(self):
        self.temp.cleanup()
    def no_stage(self):
        self.assertEqual(list(self.root.glob(".mlx-stage-*")),[])
    def test_exact_repeat(self):
        a,b=self.root/"a",self.root/"b"
        self.assertEqual(export_mlx(self.data,a),export_mlx(self.data,b))
        self.assertEqual(contents(a),contents(b));self.no_stage()
        self.assertEqual(json.loads((a/"translation-receipt.json").read_text())["counts"],{"train":1,"valid":1,"test":1})
    def test_late_split_tamper_no_destination(self):
        p=self.data/"test.jsonl";p.write_bytes(p.read_bytes()+b"\n")
        out=self.root/"out"
        with self.assertRaises(ValueError):export_mlx(self.data,out)
        self.assertFalse(out.exists());self.no_stage()
    def test_late_image_tamper_no_destination(self):
        row=json.loads((self.data/"test.jsonl").read_text())
        p=self.data/row["image"];p.write_bytes(p.read_bytes()+b"tamper")
        out=self.root/"out"
        with self.assertRaises(ValueError):export_mlx(self.data,out)
        self.assertFalse(out.exists());self.no_stage()
    def test_count_and_program_digest_rejected(self):
        p=self.data/"manifest.json";orig=json.loads(p.read_text())
        for field,value in (("count",2),("program_sha256","0"*64)):
            m=json.loads(json.dumps(orig));m["splits"]["test"][field]=value;p.write_text(json.dumps(m))
            out=self.root/"out"
            with self.assertRaises(ValueError):export_mlx(self.data,out)
            self.assertFalse(out.exists());self.no_stage()
    def test_existing_empty_and_nonempty_destinations(self):
        out=self.root/"out";out.mkdir()
        with self.assertRaises(FileExistsError):export_mlx(self.data,out)
        self.assertEqual(list(out.iterdir()),[])
        (out/"sentinel").write_bytes(b"keep")
        with self.assertRaises(FileExistsError):export_mlx(self.data,out)
        self.assertEqual(contents(out),{"sentinel":digest(b"keep")});self.no_stage()
    def test_no_replace_at_publish(self):
        stage=self.root/"stage";stage.mkdir();(stage/"payload").write_bytes(b"test")
        out=self.root/"out";out.mkdir()
        with self.assertRaises(OSError):publish_new_directory(stage,out)
        self.assertTrue(stage.is_dir());self.assertEqual(list(out.iterdir()),[])
    def test_concurrent_publish(self):
        out=self.root/"out";barrier=threading.Barrier(2)
        def run():
            barrier.wait(timeout=10)
            try:export_mlx(self.data,out);return "success"
            except FileExistsError:return "exists"
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            result=list(pool.map(lambda _:run(),range(2)))
        self.assertEqual(sorted(result),["exists","success"])
        reference=self.root/"reference";export_mlx(self.data,reference)
        self.assertEqual(contents(out),contents(reference));self.no_stage()
    def test_reject_source_subdirectory(self):
        for out in (self.data/"out",self.data/"nested"/"out"):
            with self.assertRaises(ValueError):export_mlx(self.data,out)
            self.assertFalse(out.exists())
        self.assertFalse((self.data/"nested").exists())
if __name__=="__main__":unittest.main(verbosity=2)
