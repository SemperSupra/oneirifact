#!/usr/bin/env python3
"""Independent cache controls; synthetic features, no upstream weights."""
import shutil, tempfile, unittest
from pathlib import Path
import torch
from feature_cache import key_for,read_cache,write_cache

class CacheTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.identity={"model_manifest":"a"*64,"device":"cpu","dtype":"float32"}
        self.images=[{"sha256":"b"*64},{"sha256":"c"*64}]
        self.key=key_for(self.identity,self.images)
        self.z=torch.arange(16,dtype=torch.float32).reshape(2,8)
    def tearDown(self):self.temp.cleanup()
    def test_roundtrip(self):
        self.assertIsNone(read_cache(self.root,self.key,2,8))
        z,shape=write_cache(self.root,self.key,self.z,[4,4])
        self.assertTrue(torch.equal(z,self.z));self.assertEqual(shape,[4,4])
        z,shape=read_cache(self.root,self.key,2,8)
        self.assertTrue(torch.equal(z,self.z));self.assertEqual(shape,[4,4])
        self.assertEqual(len(list(self.root.iterdir())),1)
    def test_identity_separates_order_and_device(self):
        self.assertNotEqual(self.key,key_for(self.identity,self.images[::-1]))
        self.assertNotEqual(self.key,key_for(dict(self.identity,device="cuda"),self.images))
    def test_wrong_identity_rejected(self):
        write_cache(self.root,self.key,self.z,[4,4])
        other=key_for(self.identity,self.images[::-1])
        shutil.copyfile(self.root/(self.key+".safetensors"),self.root/(other+".safetensors"))
        with self.assertRaises(ValueError):read_cache(self.root,other,2,8)
    def test_payload_tamper(self):
        write_cache(self.root,self.key,self.z,[4,4])
        p=self.root/(self.key+".safetensors");b=p.read_bytes()
        p.write_bytes(b[:-1]+bytes([b[-1]^1]))
        with self.assertRaises(ValueError):read_cache(self.root,self.key,2,8)
    def test_shape_and_nonfinite(self):
        write_cache(self.root,self.key,self.z,[4,4])
        with self.assertRaises(ValueError):read_cache(self.root,self.key,1,16)
        with self.assertRaises(ValueError):write_cache(self.root,"d"*64,self.z*float("nan"),[4,4])
        with self.assertRaises(ValueError):write_cache(self.root,"e"*64,self.z,[0,4])
        self.assertFalse((self.root/("e"*64+".safetensors")).exists())
    def test_no_overwrite(self):
        write_cache(self.root,self.key,self.z,[4,4]);p=self.root/(self.key+".safetensors");b=p.read_bytes()
        write_cache(self.root,self.key,self.z,[4,4]);self.assertEqual(p.read_bytes(),b)
        with self.assertRaises(ValueError):write_cache(self.root,self.key,self.z+1,[4,4])
        self.assertEqual(p.read_bytes(),b);self.assertEqual(len(list(self.root.iterdir())),1)
if __name__=="__main__":unittest.main(verbosity=2)
