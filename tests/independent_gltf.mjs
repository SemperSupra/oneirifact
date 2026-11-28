/* Independent GLB numerical witness. No product evaluator, matrix, skinning or
 * exporter code is imported. Matrices are row-major internally; GLB input is
 * decoded from actual accessor bytes. All skin influence sets are evaluated.
 */
import assert from 'node:assert/strict';
const rowIdentity=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];
const transpose=a=>Array.from({length:16},(_,i)=>a[(i%4)*4+Math.floor(i/4)]);
const multiply=(a,b)=>Array.from({length:16},(_,i)=>[0,1,2,3].reduce((sum,k)=>sum+a[Math.floor(i/4)*4+k]*b[k*4+i%4],0));
const normalized=q=>{const n=Math.hypot(...q);assert(n>0);return q.map(v=>v/n);};
function rotationBetween(a,b,t){let d=a.reduce((sum,x,i)=>sum+x*b[i],0);if(d<0){d=-d;b=b.map(x=>-x);}if(d>.9995)return normalized(a.map((x,i)=>x+t*(b[i]-x)));const theta=Math.acos(Math.min(1,Math.max(-1,d))),s=Math.sin(theta);return normalized(a.map((x,i)=>(x*Math.sin((1-t)*theta)+b[i]*Math.sin(t*theta))/s));}
function matrixTRS(translation,rotation,scale){
  const [x,y,z,w]=normalized(rotation),[a,b,c]=scale,[tx,ty,tz]=translation;
  return [(1-2*(y*y+z*z))*a,2*(x*y-z*w)*b,2*(x*z+y*w)*c,tx,2*(x*y+z*w)*a,(1-2*(x*x+z*z))*b,2*(y*z-x*w)*c,ty,2*(x*z-y*w)*a,2*(y*z+x*w)*b,(1-2*(x*x+y*y))*c,tz,0,0,0,1];
}
function inverseRigidRow(m){
  const result=rowIdentity.slice();for(let r=0;r<3;r++)for(let c=0;c<3;c++)result[r*4+c]=m[c*4+r];
  for(let r=0;r<3;r++)result[r*4+3]=-[0,1,2].reduce((n,c)=>n+result[r*4+c]*m[c*4+3],0);return result;
}
const transform=(m,p)=>[0,1,2].map(r=>m[r*4]*p[0]+m[r*4+1]*p[1]+m[r*4+2]*p[2]+m[r*4+3]);

function decode(raw){
  const bytes=raw instanceof Uint8Array?raw:new Uint8Array(raw),view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
  assert.equal(view.getUint32(0,true),0x46546c67);assert.equal(view.getUint32(4,true),2);assert.equal(view.getUint32(8,true),bytes.length);
  const jsonLength=view.getUint32(12,true);assert.equal(view.getUint32(16,true),0x4e4f534a);
  const doc=JSON.parse(new TextDecoder().decode(bytes.subarray(20,20+jsonLength))),binary=28+jsonLength;
  assert.equal(view.getUint32(24+jsonLength,true),0x004e4942);
  const width={SCALAR:1,VEC2:2,VEC3:3,VEC4:4,MAT4:16},type={5120:[1,'getInt8',127],5121:[1,'getUint8',255],5122:[2,'getInt16',32767],5123:[2,'getUint16',65535],5125:[4,'getUint32',4294967295],5126:[4,'getFloat32',1]};
  const cache=new Map();
  function accessor(index){
    if(cache.has(index))return cache.get(index);const a=doc.accessors[index],b=doc.bufferViews[a.bufferView];assert(!a.sparse);
    const [size,method,denominator]=type[a.componentType],components=width[a.type],stride=b.byteStride||size*components,offset=binary+(b.byteOffset||0)+(a.byteOffset||0),data=new Float64Array(a.count*components);
    for(let i=0;i<a.count;i++)for(let j=0;j<components;j++){let v=view[method](offset+i*stride+j*size,true);if(a.normalized)v=Math.max(-1,v/denominator);data[i*components+j]=v;}
    const value={data,width:components,count:a.count,offset,stride,size};cache.set(index,value);return value;
  }
  return {doc,bytes,view,accessor};
}

function evaluateGLB(source,name,time,restOnly=false){
  const {doc,accessor}=source;
  const values=doc.nodes.map(n=>({translation:n.translation?.slice()||[0,0,0],rotation:n.rotation?.slice()||[0,0,0,1],scale:n.scale?.slice()||[1,1,1],matrix:n.matrix}));
  if(!restOnly){
    const animation=doc.animations.find(a=>a.name===name);assert(animation,'Named exported animation');
    for(const channel of animation.channels){
      const sampler=animation.samplers[channel.sampler];assert(['LINEAR','STEP'].includes(sampler.interpolation||'LINEAR'),'Supported independent interpolation');assert(['translation','rotation','scale'].includes(channel.target.path),'Supported independent animation target');const ts=accessor(sampler.input).data,out=accessor(sampler.output),w=out.width;let i=0;
      while(i+1<ts.length&&ts[i+1]<=time)i++;let a=Array.from(out.data.subarray(i*w,(i+1)*w));
      if(i+1<ts.length&&sampler.interpolation!=='STEP'){const b=Array.from(out.data.subarray((i+1)*w,(i+2)*w)),t=Math.min(1,Math.max(0,(time-ts[i])/(ts[i+1]-ts[i])));a=channel.target.path==='rotation'?rotationBetween(a,b,t):a.map((x,j)=>x+t*(b[j]-x));}
      values[channel.target.node][channel.target.path]=a;
    }
  }
  const parents=new Map();doc.nodes.forEach((n,i)=>(n.children||[]).forEach(c=>parents.set(c,i)));const worlds=[];
  function world(i){if(worlds[i])return worlds[i];const n=values[i],local=n.matrix?transpose(n.matrix):matrixTRS(n.translation,n.rotation,n.scale);worlds[i]=parents.has(i)?multiply(world(parents.get(i)),local):local;return worlds[i];}
  values.forEach((_,i)=>world(i));
  const palettes=(doc.skins||[]).map(s=>{const inverse=accessor(s.inverseBindMatrices).data;return s.joints.map((j,i)=>multiply(worlds[j],transpose(inverse.subarray(i*16,(i+1)*16))));});
  const meshes=[];
  doc.nodes.forEach((node,ni)=>{if(node.mesh===undefined)return;for(const primitive of doc.meshes[node.mesh].primitives){
    const position=accessor(primitive.attributes.POSITION).data,points=new Float64Array(position.length),sets=[];
    for(let k=0;primitive.attributes['WEIGHTS_'+k]!==undefined;k++)sets.push([accessor(primitive.attributes['JOINTS_'+k]).data,accessor(primitive.attributes['WEIGHTS_'+k]).data]);
    for(let i=0;i<position.length/3;i++){
      const p=Array.from(position.subarray(i*3,i*3+3));
      if(node.skin===undefined)points.set(transform(worlds[ni],p),i*3);
      else for(const [joints,weights] of sets)for(let k=0;k<4;k++){const w=weights[i*4+k];if(!w)continue;const q=transform(palettes[node.skin][joints[i*4+k]],p);for(let axis=0;axis<3;axis++)points[i*3+axis]+=w*q[axis];}
    }
    meshes.push({node:ni,skin:node.skin,primitive,position,points});
  }});
  return {worlds,palettes,meshes};
}

export {decode as decodeIndependentGLB,evaluateGLB as evaluateIndependentGLB,transpose,inverseRigidRow};
