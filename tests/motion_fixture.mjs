/* Resolve actual release-pack model paths from their catalogs. The optional
 * flat file layout supports local, byte-identical fixtures; it never changes
 * which package asset identity is exercised by a test.
 */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';

async function readIfPresent(filename){
  try{return await fs.readFile(filename)}catch(error){if(error.code==='ENOENT')return null;throw error}
}

export async function readMotionFixture(directory,fileOrId){
  const root=path.resolve(directory),id=fileOrId.replace(/\.glb$/,''),entries=await fs.readdir(root,{withFileTypes:true});
  assert(/^[a-z0-9-]+$/.test(id),'Invalid motion fixture package ID');
  const catalogs=[path.join(root,'catalog.json'),...entries.filter(e=>e.isDirectory()).map(e=>path.join(root,e.name,'catalog.json')),...entries.filter(e=>e.isFile()&&e.name.endsWith('-catalog.json')).map(e=>path.join(root,e.name))];
  const matches=[];
  for(const filename of catalogs){
    const raw=await readIfPresent(filename);if(!raw)continue;
    assert(raw.byteLength<2*1024*1024,'Motion fixture catalog budget');
    const catalog=JSON.parse(raw);if(catalog.schema!=='oneirifact.motion-browser/v1')continue;
    for(const record of catalog.packages||[])if(record.id===id)matches.push({filename,asset:record.assets?.model});
  }
  assert.equal(matches.length,1,`Expected one catalog model identity for ${id}; found ${matches.length}`);
  const {filename,asset}=matches[0];
  assert(asset&&typeof asset.path==='string'&&!path.isAbsolute(asset.path)&&!asset.path.split(/[\\/]/).includes('..')&&/^[a-f0-9]{64}$/.test(asset.sha256)&&Number.isSafeInteger(asset.bytes)&&asset.bytes>0,'Invalid motion fixture model descriptor');
  const packed=path.resolve(path.dirname(filename),asset.path),flat=path.join(root,id+'.glb');
  const bytes=await readIfPresent(packed)||await readIfPresent(flat);
  assert(bytes,`Restored model missing: ${packed}`);
  assert.equal(bytes.byteLength,asset.bytes,`Motion fixture byte count differs: ${id}`);
  assert.equal(createHash('sha256').update(bytes).digest('hex'),asset.sha256,`Motion fixture digest differs: ${id}`);
  return bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength);
}
