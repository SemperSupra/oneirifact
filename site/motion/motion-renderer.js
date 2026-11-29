/* Original WebGL2 display: all three skin sets, with a GPU readback qualification hook. */
import {IDENTITY,multiply} from './motion-runtime.js';
import {ANATOMY_BINDING_VERSION,assertRigidAnatomyPose,assertAnatomySkinningLayout} from './anatomy-motion.js';
import {canvasPixelSize} from './adaptive-workspace.js';
const VERTEX=`#version 300 es
precision highp float;
layout(location=0) in vec3 position;
layout(location=1) in vec3 normal;
layout(location=2) in vec4 joints0;
layout(location=3) in vec4 weights0;
layout(location=4) in vec4 joints1;
layout(location=5) in vec4 weights1;
layout(location=6) in vec4 joints2;
layout(location=7) in vec4 weights2;
uniform bool skinned;
uniform bool rigidAnatomy;
uniform sampler2D boneMatrices;
uniform mat4 nodeMatrix;
uniform mat4 viewProjection;
out vec3 worldPosition;
out vec3 worldNormal;
mat4 bone(float index){int j=int(index);return mat4(texelFetch(boneMatrices,ivec2(0,j),0),texelFetch(boneMatrices,ivec2(1,j),0),texelFetch(boneMatrices,ivec2(2,j),0),texelFetch(boneMatrices,ivec2(3,j),0));}
mat4 group(vec4 joints,vec4 weights){return weights.x*bone(joints.x)+weights.y*bone(joints.y)+weights.z*bone(joints.z)+weights.w*bone(joints.w);}
void main(){
  mat4 m=nodeMatrix;
  if(skinned){if(rigidAnatomy)m=bone(joints0.x);else m=group(joints0,weights0)+group(joints1,weights1)+group(joints2,weights2);}
  worldPosition=(m*vec4(position,1.0)).xyz;
  worldNormal=normalize(mat3(m)*normal);
  gl_Position=viewProjection*vec4(worldPosition,1.0);
}`;
const FRAGMENT=`#version 300 es
precision highp float;
in vec3 worldPosition;
in vec3 worldNormal;
uniform vec4 baseColor;
out vec4 color;
void main(){vec3 n=normalize(worldNormal);if(!gl_FrontFacing)n=-n;
float key=max(dot(n,normalize(vec3(-0.5,0.8,0.9))),0.0);float rim=max(dot(n,normalize(vec3(0.7,0.3,-0.5))),0.0);
vec3 light=vec3(0.35)+vec3(0.65,0.65,0.62)*key+vec3(0.14,0.22,0.25)*rim;
color=vec4(pow(max(baseColor.rgb*light,vec3(0.0)),vec3(1.0/2.2)),baseColor.a);}`;
const norm=a=>{const n=Math.hypot(...a)||1;return a.map(x=>x/n)};
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const dot=(a,b)=>a.reduce((v,x,i)=>v+x*b[i],0);
function lookAt(eye,target){const z=norm(eye.map((x,i)=>x-target[i])),x=norm(cross([0,1,0],z)),y=cross(z,x);return new Float64Array([x[0],y[0],z[0],0,x[1],y[1],z[1],0,x[2],y[2],z[2],0,-dot(x,eye),-dot(y,eye),-dot(z,eye),1])}
function perspective(aspect){const f=1/Math.tan(Math.PI/8),near=.01,far=100;return new Float64Array([f/aspect,0,0,0,0,f,0,0,0,0,(far+near)/(near-far),-1,0,0,2*far*near/(near-far),0])}
export class MotionRenderer{
  constructor(canvas,model){
    this.canvas=canvas;this.model=model;const gl=canvas.getContext('webgl2',{antialias:true,alpha:false,preserveDrawingBuffer:true});if(!gl)throw Error('WebGL2 is unavailable. The rendered video and native downloads remain available.');this.gl=gl;this.resources=[];
    const compile=(type,source)=>{const s=gl.createShader(type);gl.shaderSource(s,source);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));return s};
    const p=gl.createProgram(),vs=compile(gl.VERTEX_SHADER,VERTEX),fs=compile(gl.FRAGMENT_SHADER,FRAGMENT);gl.attachShader(p,vs);gl.attachShader(p,fs);gl.transformFeedbackVaryings(p,['worldPosition'],gl.INTERLEAVED_ATTRIBS);gl.linkProgram(p);gl.deleteShader(vs);gl.deleteShader(fs);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));this.program=p;
    this.uniforms=Object.fromEntries(['skinned','rigidAnatomy','boneMatrices','nodeMatrix','viewProjection','baseColor'].map(k=>[k,gl.getUniformLocation(p,k)]));
    if(gl.getParameter(gl.MAX_VERTEX_ATTRIBS)<8||gl.getParameter(gl.MAX_VERTEX_TEXTURE_IMAGE_UNITS)<1)throw Error('Full-weight shader limits are unavailable on this device.');
    const attribute=(index,width,data)=>{const b=gl.createBuffer();this.resources.push(b);gl.bindBuffer(gl.ARRAY_BUFFER,b);gl.bufferData(gl.ARRAY_BUFFER,data instanceof Float32Array?data:new Float32Array(data),gl.STATIC_DRAW);gl.enableVertexAttribArray(index);gl.vertexAttribPointer(index,width,gl.FLOAT,false,0,0)};
    this.draws=model.meshes.map(m=>{const vao=gl.createVertexArray();gl.bindVertexArray(vao);attribute(0,3,m.position);attribute(1,3,m.normals);for(let i=0;i<3;i++){attribute(2+i*2,4,m.joints[i]||new Float32Array(m.count*4));attribute(3+i*2,4,m.weights[i]||new Float32Array(m.count*4))}
      const indices=new Uint32Array(m.displayIndices||m.indices),index=gl.createBuffer();this.resources.push(index);gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,index);gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,indices,gl.STATIC_DRAW);return {vao,index,count:indices.length};});gl.bindVertexArray(null);
    this.textures=model.skins.map(s=>{if(s.joints.length>gl.getParameter(gl.MAX_TEXTURE_SIZE))throw Error('Skin exceeds device bone texture height.');const t=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.NEAREST);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.NEAREST);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA32F,4,s.joints.length,0,gl.RGBA,gl.FLOAT,null);return t});
    // A real texture also remains bound for rigid primitives, avoiding incomplete sampler state.
    this.rigidTexture=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,this.rigidTexture);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.NEAREST);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.NEAREST);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA32F,4,1,0,gl.RGBA,gl.FLOAT,new Float32Array(IDENTITY));
    this.anatomy=null;this.anatomyDraws=[];this.anatomyResources=[];this.systemVisibility=new Map();this.anatomyPartSelection=null;this.exteriorMode='solid';
    this.wardrobe=null;this.wardrobeVisible=true;this.wardrobeDraws=[];this.wardrobeResources=[];this.wardrobeBodyDraws=new Map();this.hiddenSourceMeshes=new Set();
    this.azimuth=model.animation.name.includes('swimming')?1.15:.3;this.elevation=model.animation.name.includes('swimming')?.25:.12;this.follow=true;this.frame();this.upload();this.bindInteraction();this.draw();
  }
  attachAnatomy(binding){
    if(!binding?.meshes?.length)throw Error('No derived anatomical meshes were supplied.');
    if(binding.receipt?.schema!==ANATOMY_BINDING_VERSION)throw Error('The anatomical display requires the current reviewed reference binding.');
    assertAnatomySkinningLayout(this.model,binding);
    assertRigidAnatomyPose(this.model,binding);
    const g=this.gl,resources=[],draws=[];
    // The overlay owns separate buffers. Original geometry, palettes and camera are untouched.
    try{
      for(const m of binding.meshes){
        const vao=g.createVertexArray();const draw={vao,count:m.indices.length};draws.push(draw);g.bindVertexArray(vao);
        const attr=(index,width,data)=>{const b=g.createBuffer();resources.push(b);g.bindBuffer(g.ARRAY_BUFFER,b);g.bufferData(g.ARRAY_BUFFER,data instanceof Float32Array?data:new Float32Array(data),g.STATIC_DRAW);g.enableVertexAttribArray(index);g.vertexAttribPointer(index,width,g.FLOAT,false,0,0)};
        attr(0,3,m.position);attr(1,3,m.normals);
        for(let i=0;i<3;i++){if(m.joints[i]&&m.weights[i]){attr(2+i*2,4,m.joints[i]);attr(3+i*2,4,m.weights[i])}else{for(const index of [2+i*2,3+i*2]){g.disableVertexAttribArray(index);g.vertexAttrib4f(index,0,0,0,0)}}}
        const index=g.createBuffer();resources.push(index);g.bindBuffer(g.ELEMENT_ARRAY_BUFFER,index);g.bufferData(g.ELEMENT_ARRAY_BUFFER,new Uint32Array(m.indices),g.STATIC_DRAW);
      }
      if(g.getError()!==g.NO_ERROR)throw Error('The device could not allocate the anatomical display.');
    }catch(e){for(const d of draws)g.deleteVertexArray(d.vao);for(const b of resources)g.deleteBuffer(b);g.bindVertexArray(null);throw e}
    this.clearAnatomy();this.anatomy=binding;this.anatomy.layers=binding.meshes;this.anatomyDraws=draws;this.anatomyResources=resources;
    for(const m of binding.meshes)for(const system of m.memberships||[m.system])this.systemVisibility.set(system,!['skin','muscular','other'].includes(system));
    g.bindVertexArray(null);this.draw();
  }
  clearAnatomy(){const g=this.gl;for(const d of this.anatomyDraws||[])g.deleteVertexArray(d.vao);for(const b of this.anatomyResources||[])g.deleteBuffer(b);this.anatomyDraws=[];this.anatomyResources=[];this.anatomy=null;this.systemVisibility.clear();this.anatomyPartSelection=null}
  attachWardrobe(binding){
    if(binding?.receipt?.schema!=='oneirifact.wardrobe-binding/v1')throw Error('Unsupported fitted clothing binding.');
    const g=this.gl,resources=[],draws=[],bodyDraws=new Map();
    try{for(const m of binding.meshes){
      if(!this.textures[m.skin]||m.weightSets!==3)throw Error('Clothing must retain the complete source skin.');
      const indices=m.displayIndices||m.indices;
      if(m.position.length!==m.count*3||m.normals.length!==m.count*3||m.joints.length!==3||m.weights.length!==3||m.joints.some(j=>j.length!==m.count*4)||m.weights.some(w=>w.length!==m.count*4)||indices.length%3!==0)throw Error('Clothing arrays do not match the complete source layout.');
      const vao=g.createVertexArray();draws.push({vao,count:indices.length});g.bindVertexArray(vao);
      const attr=(index,width,data)=>{const b=g.createBuffer();resources.push(b);g.bindBuffer(g.ARRAY_BUFFER,b);g.bufferData(g.ARRAY_BUFFER,data instanceof Float32Array?data:new Float32Array(data),g.STATIC_DRAW);g.enableVertexAttribArray(index);g.vertexAttribPointer(index,width,g.FLOAT,false,0,0)};
      attr(0,3,m.position);attr(1,3,m.normals);for(let s=0;s<3;s++){attr(2+s*2,4,m.joints[s]);attr(3+s*2,4,m.weights[s]);}
      const b=g.createBuffer();resources.push(b);g.bindBuffer(g.ELEMENT_ARRAY_BUFFER,b);g.bufferData(g.ELEMENT_ARRAY_BUFFER,new Uint32Array(indices),g.STATIC_DRAW);
    }
    g.bindVertexArray(null);
    for(const mask of binding.bodyDisplayMasks||[]){
      const body=this.model.meshes[mask.meshIndex];
      if(!body||body.count!==13380||bodyDraws.has(mask.meshIndex)||mask.indices.length%6!==0||mask.indices.length>body.indices.length||Array.from(mask.indices).some(i=>!Number.isInteger(i)||i<0||i>=body.count))throw Error('Invalid removable source body coverage.');
      const index=g.createBuffer();resources.push(index);g.bindBuffer(g.ELEMENT_ARRAY_BUFFER,index);g.bufferData(g.ELEMENT_ARRAY_BUFFER,new Uint32Array(mask.indices),g.STATIC_DRAW);bodyDraws.set(mask.meshIndex,{index,count:mask.indices.length});
    }
    if(g.getError()!==g.NO_ERROR)throw Error('The device could not allocate fitted clothing.');
    }catch(e){for(const d of draws)g.deleteVertexArray(d.vao);for(const b of resources)g.deleteBuffer(b);g.bindVertexArray(null);throw e}
    this.clearWardrobe();this.wardrobe=binding;this.wardrobeDraws=draws;this.wardrobeResources=resources;this.wardrobeBodyDraws=bodyDraws;this.hiddenSourceMeshes=new Set(binding.hiddenSourceMeshIndices);g.bindVertexArray(null);this.draw();
  }
  clearWardrobe(){const g=this.gl;for(const i of this.wardrobeBodyDraws?.keys()||[]){g.bindVertexArray(this.draws[i].vao);g.bindBuffer(g.ELEMENT_ARRAY_BUFFER,this.draws[i].index)}g.bindVertexArray(null);for(const d of this.wardrobeDraws||[])g.deleteVertexArray(d.vao);for(const b of this.wardrobeResources||[])g.deleteBuffer(b);this.wardrobeDraws=[];this.wardrobeResources=[];this.wardrobeBodyDraws=new Map();this.wardrobe=null;this.hiddenSourceMeshes=new Set()}
  setWardrobeVisible(visible){this.wardrobeVisible=Boolean(visible);this.draw()}
  bindWardrobeMesh(i,vp){const g=this.gl,m=this.wardrobe.meshes[i],u=this.uniforms;g.bindVertexArray(this.wardrobeDraws[i].vao);g.uniform1i(u.skinned,true);g.uniform1i(u.rigidAnatomy,false);g.uniformMatrix4fv(u.nodeMatrix,false,new Float32Array(IDENTITY));g.uniformMatrix4fv(u.viewProjection,false,new Float32Array(vp));g.uniform4fv(u.baseColor,m.color);g.activeTexture(g.TEXTURE0);g.bindTexture(g.TEXTURE_2D,this.textures[m.skin]);g.uniform1i(u.boneMatrices,0)}
  setSystemVisible(id,visible){if(!this.systemVisibility.has(id))throw Error('Unknown anatomical system: '+id);this.systemVisibility.set(id,Boolean(visible));this.draw()}
  anatomyMeshVisible(mesh){return (mesh.memberships||[mesh.system]).some(system=>this.systemVisibility.get(system))}
  setAnatomyPartSelection(keys=null){
    if(!this.anatomy)throw Error('Load anatomy before selecting structures.');
    const known=new Set(this.anatomy.meshes.flatMap(m=>m.parts.map(p=>m.actorIndex+':'+p.id)));
    if(keys!==null&&(!Array.isArray(keys)||keys.some(k=>typeof k!=='string'||!known.has(k))))throw Error('Unknown anatomical structure.');
    this.anatomyPartSelection=keys===null?null:new Set(keys);this.draw();
  }
  drawAnatomyMesh(i,vp){
    const g=this.gl,m=this.anatomy.meshes[i];this.bindAnatomyMesh(i,vp);
    if(this.anatomyPartSelection===null){g.drawElements(g.TRIANGLES,this.anatomyDraws[i].count,g.UNSIGNED_INT,0);return}
    for(const part of m.parts)if(this.anatomyPartSelection.has(m.actorIndex+':'+part.id))g.drawElements(g.TRIANGLES,part.indexCount,g.UNSIGNED_INT,part.firstIndex*4);
  }
  setExteriorMode(mode){if(!['solid','ghost','hidden'].includes(mode))throw Error('Unknown exterior display mode.');this.exteriorMode=mode;this.draw()}
  bindAnatomyMesh(i,vp){const g=this.gl,m=this.anatomy.meshes[i],u=this.uniforms;g.bindVertexArray(this.anatomyDraws[i].vao);g.uniform1i(u.skinned,true);g.uniform1i(u.rigidAnatomy,m.skinningMode==='RIGID_COMPONENT');g.uniformMatrix4fv(u.nodeMatrix,false,new Float32Array(IDENTITY));g.uniformMatrix4fv(u.viewProjection,false,new Float32Array(vp));g.uniform4fv(u.baseColor,m.color);g.activeTexture(g.TEXTURE0);g.bindTexture(g.TEXTURE_2D,this.textures[m.skin]);g.uniform1i(u.boneMatrices,0)}
  upload(){if(this.anatomy)assertRigidAnatomyPose(this.model,this.anatomy);const g=this.gl;this.model.palettes.forEach((p,i)=>{g.bindTexture(g.TEXTURE_2D,this.textures[i]);g.texSubImage2D(g.TEXTURE_2D,0,0,0,4,p.length/16,g.RGBA,g.FLOAT,p)})}
  pose(name,time){this.model.pose(name,time);this.upload();this.draw()}
  frame(includeContext=false){this.followNode=null;this.faceSkinIndex=null;const useSkins=!includeContext&&this.model.meshes.some(m=>m.skin!==undefined);this.frameScope=useSkins?'actors':'scene';const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];for(let m=0;m<this.model.meshes.length;m++){if(useSkins&&this.model.meshes[m].skin===undefined)continue;const v=this.model.vertices(m);for(let i=0;i<v.length;i++) {const k=i%3;lo[k]=Math.min(lo[k],v[i]);hi[k]=Math.max(hi[k],v[i])}}
    this.frameBounds(lo,hi,useSkins?'actors':'scene');
  }
  frameBounds(lo,hi,scope){
    if(lo.some((v,i)=>!Number.isFinite(v)||!Number.isFinite(hi[i])||hi[i]<v))throw Error('No finite geometry to frame.');
    this.frameScope=scope;this.target=lo.map((x,i)=>(x+hi[i])/2);
    const z=[Math.cos(this.elevation)*Math.sin(this.azimuth),Math.sin(this.elevation),Math.cos(this.elevation)*Math.cos(this.azimuth)],x=norm(cross([0,1,0],z)),y=cross(z,x),tan=Math.tan(Math.PI/8),aspect=this.canvas.clientWidth/this.canvas.clientHeight||4/3;
    let required=.12;for(let mask=0;mask<8;mask++){const corner=[0,1,2].map(i=>((mask>>i)&1?hi[i]:lo[i])-this.target[i]),depth=dot(corner,z);required=Math.max(required,Math.abs(dot(corner,x))/(tan*aspect)+depth,Math.abs(dot(corner,y))/tan+depth)}
    this.distance=required*1.12;this.followOrigin=this.rootPosition();this.followTarget=[...this.target];this.draw();}
  frameFace(skinIndex=0){
    const skin=this.model.skins[skinIndex];if(!skin)throw Error('Choose a valid actor face.');
    const heads=skin.joints.filter(node=>/(?:^|[_.:/])head$/.test(this.model.doc.nodes[node].name||''));if(heads.length!==1)throw Error('The source head rig is ambiguous.');
    const head=heads[0],descends=node=>{const seen=new Set();while(node!==undefined&&!seen.has(node)){if(node===head)return true;seen.add(node);node=this.model.parents.get(node)}return false};
    const facialJoints=new Set(skin.joints.map((node,i)=>descends(node)?i:-1).filter(i=>i>=0)),lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];let count=0;
    const include=(p,i)=>{for(let k=0;k<3;k++){lo[k]=Math.min(lo[k],p[i+k]);hi[k]=Math.max(hi[k],p[i+k])}count++};
    this.model.meshes.forEach((m,mi)=>{if(m.skin!==skinIndex)return;const points=this.model.vertices(mi);for(let v=0;v<m.count;v++){let weight=0;for(let set=0;set<m.weightSets;set++)for(let k=0;k<4;k++)if(facialJoints.has(m.joints[set][v*4+k]))weight+=m.weights[set][v*4+k];if(weight>=.5)include(points,v*3)}});
    // Include the actual fitted eye components, so inspecting their source
    // geometry cannot silently crop away the observed exterior/atlas offset.
    if(this.anatomy)this.anatomy.meshes.forEach((m,mi)=>{if(m.skin!==skinIndex)return;const selected=m.parts.filter(p=>p.names?.some(n=>/\b(sclera|iris|cornea)\b/i.test(n.replaceAll('_',' '))));if(!selected.length)return;const points=this.gpuAnatomyVertices(mi);for(const p of selected)for(let v=p.firstVertex;v<p.firstVertex+p.vertexCount;v++)include(points,v*3)});
    if(count===0)throw Error('The source has no supported face vertices.');this.followNode=head;this.faceSkinIndex=skinIndex;this.frameBounds(lo,hi,'face');return {skinIndex,vertices:count,bounds:{min:lo,max:hi}};
  }
  rootPosition(){const s=this.model.skins[0];if(!s)return [0,0,0];const a=this.model.worlds[this.followNode??s.joints[0]];return [a[12],a[13],a[14]]}
  matrix(){if(this.follow){const r=this.rootPosition();this.target=this.followTarget.map((x,i)=>x+r[i]-this.followOrigin[i])}const [x,y,z]=this.target,r=this.distance,e=this.elevation,a=this.azimuth;return multiply(perspective(this.canvas.width/this.canvas.height),lookAt([x+r*Math.cos(e)*Math.sin(a),y+r*Math.sin(e),z+r*Math.cos(e)*Math.cos(a)],this.target))}
  bindMesh(i,vp){const g=this.gl,m=this.model.meshes[i],u=this.uniforms;g.bindVertexArray(this.draws[i].vao);g.uniform1i(u.skinned,m.skin!==undefined);g.uniform1i(u.rigidAnatomy,false);g.uniformMatrix4fv(u.nodeMatrix,false,new Float32Array(this.model.worlds[m.node]));g.uniformMatrix4fv(u.viewProjection,false,new Float32Array(vp));g.uniform4fv(u.baseColor,m.color);g.activeTexture(g.TEXTURE0);g.bindTexture(g.TEXTURE_2D,m.skin===undefined?this.rigidTexture:this.textures[m.skin]);g.uniform1i(u.boneMatrices,0)}
  draw(){
    if(!this.gl||!this.target)return;const g=this.gl,c=this.canvas,cssW=Math.max(1,c.clientWidth),cssH=Math.max(1,c.clientHeight),budget=globalThis.innerWidth>=1500?8000000:4000000,frameSize=canvasPixelSize(cssW,cssH,Math.max(1,globalThis.devicePixelRatio||1),{pixelBudget:budget}),w=frameSize.width,h=frameSize.height;if(c.width!==w||c.height!==h){c.width=w;c.height=h}
    g.viewport(0,0,w,h);g.clearColor(.055,.078,.095,1);g.depthMask(true);g.disable(g.BLEND);g.clear(g.COLOR_BUFFER_BIT|g.DEPTH_BUFFER_BIT);g.enable(g.DEPTH_TEST);g.disable(g.CULL_FACE);g.useProgram(this.program);const vp=this.matrix();
    for(let i=0;i<this.draws.length;i++){const skin=this.model.meshes[i].skin!==undefined;if(this.model.meshes[i].displayHidden||this.hiddenSourceMeshes.has(i)||(!this.wardrobeVisible||this.exteriorMode!=='solid')&&this.wardrobe?.sourceApparelMeshIndices.includes(i)||skin&&this.exteriorMode!=='solid')continue;this.bindMesh(i,vp);const draw=this.wardrobeVisible&&this.exteriorMode==='solid'&&this.wardrobeBodyDraws.get(i)||this.draws[i];g.bindBuffer(g.ELEMENT_ARRAY_BUFFER,draw.index);g.drawElements(g.TRIANGLES,draw.count,g.UNSIGNED_INT,0)}
    if(this.exteriorMode==='solid'&&this.wardrobeVisible&&this.wardrobe)for(let i=0;i<this.wardrobeDraws.length;i++){if(this.wardrobe.meshes[i].displayHidden)continue;this.bindWardrobeMesh(i,vp);g.drawElements(g.TRIANGLES,this.wardrobeDraws[i].count,g.UNSIGNED_INT,0)}
    if(this.anatomy){for(let i=0;i<this.anatomyDraws.length;i++){const m=this.anatomy.meshes[i];if(!this.anatomyMeshVisible(m)||m.color[3]<1)continue;this.drawAnatomyMesh(i,vp)}}
    // Ghost shells are context only. They do not write depth or become camera bounds.
    g.enable(g.BLEND);g.blendFunc(g.SRC_ALPHA,g.ONE_MINUS_SRC_ALPHA);g.depthMask(false);
    if(this.anatomy){for(let i=0;i<this.anatomyDraws.length;i++){const m=this.anatomy.meshes[i];if(!this.anatomyMeshVisible(m)||m.color[3]>=1)continue;this.drawAnatomyMesh(i,vp)}}
    if(this.exteriorMode==='ghost')for(let i=0;i<this.draws.length;i++){const m=this.model.meshes[i];if(m.skin===undefined||m.displayHidden)continue;this.bindMesh(i,vp);g.bindBuffer(g.ELEMENT_ARRAY_BUFFER,this.draws[i].index);g.uniform4fv(this.uniforms.baseColor,[...m.color.slice(0,3),.14]);g.drawElements(g.TRIANGLES,this.draws[i].count,g.UNSIGNED_INT,0)}
    g.depthMask(true);g.disable(g.BLEND);g.bindVertexArray(null);
  }
  gpuAnatomyVertices(i){
    if(!this.anatomy?.meshes[i])throw Error('Unknown anatomical mesh.');
    const g=this.gl,m=this.anatomy.meshes[i],out=new Float32Array(m.count*3),buffer=g.createBuffer(),tf=g.createTransformFeedback();g.useProgram(this.program);this.bindAnatomyMesh(i,IDENTITY);g.bindTransformFeedback(g.TRANSFORM_FEEDBACK,tf);g.bindBuffer(g.TRANSFORM_FEEDBACK_BUFFER,buffer);g.bufferData(g.TRANSFORM_FEEDBACK_BUFFER,out.byteLength,g.STREAM_READ);g.bindBufferBase(g.TRANSFORM_FEEDBACK_BUFFER,0,buffer);g.enable(g.RASTERIZER_DISCARD);g.beginTransformFeedback(g.POINTS);g.drawArrays(g.POINTS,0,m.count);g.endTransformFeedback();g.disable(g.RASTERIZER_DISCARD);g.getBufferSubData(g.TRANSFORM_FEEDBACK_BUFFER,0,out);g.bindBufferBase(g.TRANSFORM_FEEDBACK_BUFFER,0,null);g.bindTransformFeedback(g.TRANSFORM_FEEDBACK,null);g.bindVertexArray(null);g.deleteBuffer(buffer);g.deleteTransformFeedback(tf);if(g.getError()!==g.NO_ERROR)throw Error('Anatomical GPU readback failed');return out;
  }
  gpuVertices(i){const g=this.gl,m=this.model.meshes[i],out=new Float32Array(m.count*3),buffer=g.createBuffer(),tf=g.createTransformFeedback();g.useProgram(this.program);this.bindMesh(i,IDENTITY);g.bindTransformFeedback(g.TRANSFORM_FEEDBACK,tf);g.bindBuffer(g.TRANSFORM_FEEDBACK_BUFFER,buffer);g.bufferData(g.TRANSFORM_FEEDBACK_BUFFER,out.byteLength,g.STREAM_READ);g.bindBufferBase(g.TRANSFORM_FEEDBACK_BUFFER,0,buffer);g.enable(g.RASTERIZER_DISCARD);g.beginTransformFeedback(g.POINTS);g.drawArrays(g.POINTS,0,m.count);g.endTransformFeedback();g.disable(g.RASTERIZER_DISCARD);g.getBufferSubData(g.TRANSFORM_FEEDBACK_BUFFER,0,out);g.bindBufferBase(g.TRANSFORM_FEEDBACK_BUFFER,0,null);g.bindTransformFeedback(g.TRANSFORM_FEEDBACK,null);g.bindVertexArray(null);g.deleteBuffer(buffer);g.deleteTransformFeedback(tf);if(g.getError()!==g.NO_ERROR)throw Error('Full-weight GPU readback failed');return out}
  gpuWardrobeVertices(i){const g=this.gl,m=this.wardrobe?.meshes[i];if(!m)throw Error('Unknown clothing mesh.');const out=new Float32Array(m.count*3),buffer=g.createBuffer(),tf=g.createTransformFeedback();g.useProgram(this.program);this.bindWardrobeMesh(i,IDENTITY);g.bindTransformFeedback(g.TRANSFORM_FEEDBACK,tf);g.bindBuffer(g.TRANSFORM_FEEDBACK_BUFFER,buffer);g.bufferData(g.TRANSFORM_FEEDBACK_BUFFER,out.byteLength,g.STREAM_READ);g.bindBufferBase(g.TRANSFORM_FEEDBACK_BUFFER,0,buffer);g.enable(g.RASTERIZER_DISCARD);g.beginTransformFeedback(g.POINTS);g.drawArrays(g.POINTS,0,m.count);g.endTransformFeedback();g.disable(g.RASTERIZER_DISCARD);g.getBufferSubData(g.TRANSFORM_FEEDBACK_BUFFER,0,out);g.bindBufferBase(g.TRANSFORM_FEEDBACK_BUFFER,0,null);g.bindTransformFeedback(g.TRANSFORM_FEEDBACK,null);g.bindVertexArray(null);g.deleteBuffer(buffer);g.deleteTransformFeedback(tf);if(g.getError()!==g.NO_ERROR)throw Error('Clothing GPU readback failed');return out}
  bindInteraction(){const c=this.canvas;this.events=new AbortController();const opts={signal:this.events.signal};let last=null;
    c.addEventListener('pointerdown',e=>{last=[e.clientX,e.clientY];c.setPointerCapture(e.pointerId)},opts);c.addEventListener('pointerup',()=>{last=null},opts);c.addEventListener('pointercancel',()=>{last=null},opts);
    c.addEventListener('pointermove',e=>{if(!last)return;this.azimuth-=(e.clientX-last[0])*.008;this.elevation=Math.max(-1.4,Math.min(1.4,this.elevation+(e.clientY-last[1])*.008));last=[e.clientX,e.clientY];this.draw()},opts);
    c.addEventListener('wheel',e=>{e.preventDefault();this.distance=Math.max(.3,Math.min(30,this.distance*Math.exp(e.deltaY*.001)));this.draw()},{...opts,passive:false});
    c.addEventListener('keydown',e=>{const k=e.key;let handled=true;if(k==='ArrowLeft')this.azimuth-=.12;else if(k==='ArrowRight')this.azimuth+=.12;else if(k==='ArrowUp')this.elevation=Math.min(1.4,this.elevation+.1);else if(k==='ArrowDown')this.elevation=Math.max(-1.4,this.elevation-.1);else if(k==='+'||k==='=')this.distance*=.9;else if(k==='-')this.distance*=1.1;else if(k.toLowerCase()==='r')this.frame();else handled=false;if(handled){e.preventDefault();this.draw()}},opts);
    this.observer=new ResizeObserver(()=>this.draw());this.observer.observe(c);
  }
  dispose(){this.events?.abort();this.observer?.disconnect();const g=this.gl;this.clearAnatomy();this.clearWardrobe();for(const b of this.resources)g.deleteBuffer(b);for(const d of this.draws)g.deleteVertexArray(d.vao);for(const t of [...this.textures,this.rigidTexture])g.deleteTexture(t);g.deleteProgram(this.program);this.gl=null}
}
