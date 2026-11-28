/* Display-only GLB composition over verified reusable meshes. The binary
 * geometry chunk is copied unchanged; no solid evaluator runs in the browser.
 * Canonical scene coordinates are XYZ metres, with Z up. glTF uses Y up. */
const clone=x=>JSON.parse(JSON.stringify(x));
const require=(ok,message)=>{if(!ok)throw new TypeError(message);};
const JSON_CHUNK=0x4e4f534a,BIN_CHUNK=0x004e4942;
export function parseGLB(input){
  const bytes=input instanceof Uint8Array?input:new Uint8Array(input);
  require(bytes.byteLength>=28&&bytes.byteLength<=16000000,'Invalid GLB size');
  const view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
  require(view.getUint32(0,true)===0x46546c67&&view.getUint32(4,true)===2&&view.getUint32(8,true)===bytes.byteLength,'Invalid GLB header');
  const jsonLength=view.getUint32(12,true);require(jsonLength%4===0&&jsonLength+28<=bytes.byteLength&&view.getUint32(16,true)===JSON_CHUNK,'Invalid GLB JSON chunk');
  const document=JSON.parse(new TextDecoder().decode(bytes.subarray(20,20+jsonLength)));
  const offset=20+jsonLength,length=view.getUint32(offset,true);
  require(view.getUint32(offset+4,true)===BIN_CHUNK&&offset+8+length===bytes.byteLength,'Invalid GLB binary chunk');
  require(document.asset?.version==='2.0'&&document.buffers?.length===1&&!document.buffers[0].uri,'Only embedded GLB buffers are supported');
  require(document.buffers[0].byteLength<=length&&length-document.buffers[0].byteLength<4,'GLB buffer length mismatch');
  require(!document.animations&&!document.skins&&!document.images&&!document.extensionsUsed&&!document.extensionsRequired,'Unexpected display asset capability');
  for(const node of document.nodes||[])require(Number.isInteger(node.mesh)&&!node.children&&!node.matrix,'Expected flat component GLB');
  return {document,binary:bytes.slice(offset+8),byteLength:bytes.byteLength};
}
export function encodeGLB(document,binary){
  const raw=new TextEncoder().encode(JSON.stringify(document)),jsonSize=(raw.length+3)&~3,binSize=(binary.length+3)&~3;
  const output=new Uint8Array(28+jsonSize+binSize),view=new DataView(output.buffer);
  view.setUint32(0,0x46546c67,true);view.setUint32(4,2,true);view.setUint32(8,output.length,true);
  view.setUint32(12,jsonSize,true);view.setUint32(16,JSON_CHUNK,true);output.fill(0x20,20,20+jsonSize);output.set(raw,20);
  view.setUint32(20+jsonSize,binSize,true);view.setUint32(24+jsonSize,BIN_CHUNK,true);output.set(binary,28+jsonSize);
  return output;
}
export function displayPosition([x,y,z]){return [x,z,-y];}
function multiply(a,b){return [a[3]*b[0]+a[0]*b[3]+a[1]*b[2]-a[2]*b[1],a[3]*b[1]-a[0]*b[2]+a[1]*b[3]+a[2]*b[0],a[3]*b[2]+a[0]*b[1]-a[1]*b[0]+a[2]*b[3],a[3]*b[3]-a[0]*b[0]-a[1]*b[1]-a[2]*b[2]];}
export function displayRotation(degrees){
  require(Array.isArray(degrees)&&degrees.length===3&&degrees.every(Number.isFinite),'Invalid scene rotation');
  const [x,y,z]=degrees.map(d=>d*Math.PI/360);
  // Apply X then Y then Z; conjugate by the Z-up to Y-up basis rotation.
  const q=multiply([0,0,Math.sin(z),Math.cos(z)],multiply([0,Math.sin(y),0,Math.cos(y)],[Math.sin(x),0,0,Math.cos(x)]));
  return [q[0],q[2],-q[1],q[3]];
}
export function displayTranslation(instance,recipe,amount){
  const t=[...instance.transform.translation];
  require(Number.isFinite(amount)&&amount>=0&&amount<=1,'Explode amount must be between zero and one');
  if(amount){
    const scale=recipe==='rod_hub_frame'?instance.transform.scale:1;
    if(recipe==='brick_bridge'){
      const course=/^pier_(left|right)_(\d+)$/.exec(instance.id);
      if(course){t[0]+=amount*(course[1]==='left'?-.009:.009);t[2]+=amount*Number(course[2])*.006;}
      else{t[2]+=amount*(instance.id==='bridge_deck'?.034:.060);if(instance.id.startsWith('parapet'))t[0]*=1+amount*.20;}
    }else if(recipe==='log_cabin'){
      const course=/_(\d+)$/.exec(instance.id);t[2]+=amount*(instance.id.startsWith('roof')?.060:Number(course?.[1]||0)*.004);
      if(instance.id.startsWith('roof'))t[0]+=amount*(instance.id.endsWith('left')?-.020:.020);
    }else{
      const center=[0,0,.01824744871391589*scale];for(let i=0;i<3;i++)t[i]+=(t[i]-center[i])*amount*.9;
    }
  }
  return displayPosition(t);
}
export function composeDisplay(asset,result,{explode=0,selected=null,isolate=false,visibleIds=null}={}){
  const source=asset.document,scene=result.scene,prototype=new Map();
  require(scene?.composition_mode==='scene_assembly'&&scene.instances.length>0&&scene.instances.length<=32,'Invalid source scene');
  for(const node of source.nodes){
    const x=node.extras;require(x?.oneirifact_definition_id&&x?.oneirifact_definition_hash,'Unidentified mesh');
    const key=x.oneirifact_definition_id+'@'+x.oneirifact_definition_hash;
    if(!prototype.has(key))prototype.set(key,node);
  }
  const ids=new Set(scene.instances.map(i=>i.id));
  require(selected===null||ids.has(selected),'Unknown selected part');
  require(!isolate||selected!==null,'Isolation requires a selected part');
  if(visibleIds)require(Array.isArray(visibleIds)&&visibleIds.length>0&&visibleIds.every(id=>ids.has(id)),'Unknown visible part set');
  const document=clone(source);document.nodes=[];document.meshes=[];document.materials=[];
  document.scenes=[{name:scene.name,nodes:[]}];document.scene=0;
  document.asset={version:'2.0',generator:'Oneirifact construction display composition/v1',extras:{original_generator:source.asset.generator,geometry_policy:'unchanged embedded binary component geometry',source_coordinate_basis:'[x, z, -y]',display_only_explode:explode,display_only_selection:selected,display_only_isolation:isolate}};
  for(const instance of scene.instances){
    if(isolate&&instance.id!==selected||visibleIds&&!visibleIds.includes(instance.id))continue;
    const donor=prototype.get(instance.definition_id+'@'+instance.definition_hash);require(donor,'Pinned component mesh unavailable: '+instance.definition_id);
    const mesh=clone(source.meshes[donor.mesh]);mesh.name=instance.id;
    for(const primitive of mesh.primitives){
      require(Number.isInteger(primitive.material),'Missing material');
      const material=clone(source.materials[primitive.material]);material.name='part:'+instance.id;
      if(instance.id===selected){material.emissiveFactor=[.16,.12,.02];material.pbrMetallicRoughness.baseColorFactor=[.95,.67,.17,1];}
      primitive.material=document.materials.length;document.materials.push(material);
    }
    const node={name:instance.id,mesh:document.meshes.length,
      translation:displayTranslation(instance,result.request.recipe_id,explode),rotation:displayRotation(instance.transform.rotation),
      scale:Array(3).fill(instance.transform.scale),
      extras:{oneirifact_instance_id:instance.id,oneirifact_definition_id:instance.definition_id,oneirifact_definition_hash:instance.definition_hash,
        oneirifact_source_transform:clone(instance.transform),oneirifact_display_only:explode!==0||isolate||visibleIds!==null}};
    document.scenes[0].nodes.push(document.nodes.length);document.nodes.push(node);document.meshes.push(mesh);
  }
  require(document.nodes.length>0,'Empty display');
  return {bytes:encodeGLB(document,asset.binary),document,binary:asset.binary};
}
export async function sha256(bytes){const digest=await globalThis.crypto.subtle.digest('SHA-256',bytes);return [...new Uint8Array(digest)].map(b=>b.toString(16).padStart(2,'0')).join('');}
