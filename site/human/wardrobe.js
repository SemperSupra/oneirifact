/* Original fitted clothing shells. Apparel selection is authoring policy;
 * it never changes source skin, rig, motion, anatomy or physical ability. */
import {MotionModel} from '../motion/motion-runtime.js';
export const WARDROBE_STYLES=Object.freeze(['activity','everyday','sport','swim','source','shell']);
const check=(ok,message)=>{if(!ok)throw Error(message)};
const copy=x=>JSON.parse(JSON.stringify(x));
const nameOf=(model,node)=>String(model.doc.nodes[node]?.name||'').split('__').at(-1);

export function wardrobeProfile({presentation='feminine',ageYears=30,activity='',style='activity'}={}){
  check(['feminine','masculine','blended'].includes(presentation),'Unknown wardrobe presentation');
  check(Number.isFinite(ageYears)&&ageYears>=0&&ageYears<=130,'Invalid wardrobe age');
  check(WARDROBE_STYLES.includes(style),'Unknown wardrobe style');
  check(typeof activity==='string'&&activity.length<200,'Invalid wardrobe activity');
  const aquatic=/swim|crawl|backstroke|breaststroke|butterfly|sidestroke|bathing|shower/i.test(activity);
  const exercise=/push.?up|running|jogging|squat|sit.?up|cartwheel|wrestl|karate|judo|dance|somersault|fitness/i.test(activity);
  const chosen=style==='activity'?(aquatic?'swim':exercise?'sport':'everyday'):style;
  const feminine=presentation==='feminine',infant=ageYears<2;
  if(chosen==='source')return {style:'source',presentation,ageYears,garments:[],footwear:'source',label:'Original research appearance',scope:'IMMUTABLE_SOURCE_STUDY'};
  let garments,footwear,label;
  if(chosen==='swim'){
    garments=feminine||ageYears<2?['swimsuit']:['swim_trunks'];footwear='barefoot';
    label=garments[0]==='swimsuit'?'One-piece swimwear · bare feet':'Swim trunks · bare feet';
  }else if(infant){
    garments=['romper'];footwear='barefoot';label='Infant romper · bare feet';
  }else if(chosen==='sport'){
    garments=['sport_top','sport_shorts'];footwear=/push.?up|cartwheel|wrestl|karate|judo|somersault/i.test(activity)?'barefoot':'trainers';
    label=(feminine?'Fitted sports top':'Sports T-shirt')+' · shorts · '+(footwear==='barefoot'?'bare feet':'trainers');
  }else{
    garments=['everyday_top','trousers'];footwear=feminine?'flats':'casual_shoes';
    label=(feminine?'Casual top':'Casual shirt')+' · trousers · '+(feminine?'flats':'flat shoes');
  }
  return {style:chosen,presentation,ageYears,garments,footwear,label,
    scope:'ACTIVITY_AND_LIFE_STAGE_ALIGNED_AUTHORING_DEFAULT',
    fit:'DERIVED_FULL_WEIGHT_SURFACE_SHELL',cloth_dynamics:'NOT_SIMULATED',
    footwear_contact:'FIT_AND_SUPPORT_UNQUALIFIED'};
}

function partition(model,source,triangles,{id,color,offset,actorIndex,kind}){
  const used=new Map(),sourceVertices=[];
  for(const t of triangles)for(const v of t)if(!used.has(v)){used.set(v,used.size);sourceVertices.push(v)}
  const count=used.size,position=new Float32Array(count*3),indices=new Uint32Array(triangles.length*3);
  const joints=source.joints.map(()=>new Uint16Array(count*4)),weights=source.weights.map(()=>new Float32Array(count*4));
  for(let i=0;i<count;i++){
    const v=sourceVertices[i],n=Array.from(source.normals.subarray(v*3,v*3+3)),length=Math.hypot(...n)||1;
    for(let k=0;k<3;k++)position[i*3+k]=source.position[v*3+k]+offset*n[k]/length;
    for(let s=0;s<source.weightSets;s++){
      joints[s].set(source.joints[s].subarray(v*4,v*4+4),i*4);
      weights[s].set(source.weights[s].subarray(v*4,v*4+4),i*4);
    }
  }
  triangles.forEach((t,i)=>t.forEach((v,k)=>indices[i*3+k]=used.get(v)));
  return {id,node:source.node,skin:source.skin,position,indices,normals:model.normals(position,indices),
    joints,weights,weightSets:source.weightSets,count,color,actorIndex,kind,
    exportExtras:{schema:'oneirifact.fitted-apparel/v1',id,actor_index:actorIndex,kind,
      source_vertex_indices:sourceVertices,offset_m:offset,source_weights:'ALL_RETAINED',
      material_and_contact:'AUTHORING_PROXY_NOT_CLOTH_SIMULATION'}};
}

/** Build separate display meshes. Original model arrays and bytes are untouched. */
export function buildWardrobe(model,actors,{activity=model.animation?.name||'',style='activity'}={}){
  check(Array.isArray(actors)&&actors.length===model.skins.length,'Supply one wardrobe configuration per source skin');
  const meshes=[],receipts=[];
  const sourceApparelMeshIndices=model.meshes.flatMap((m,i)=>m.skin===undefined&&/\b(shoe|stiletto|boot|sandal|shirt|trousers|clothing|apparel|(?:^|__)L heel support proxy|(?:^|__)R heel support proxy|(?:^|__)L forefoot support proxy|(?:^|__)R forefoot support proxy)\b/i.test(model.doc.nodes[m.node]?.name||'')?[i]:[]);
  const hiddenSourceMeshIndices=style==='source'?[]:sourceApparelMeshIndices;
  actors.forEach((input,actorIndex)=>{
    const skinIndex=input.skinIndex??actorIndex;
    check(Number.isInteger(skinIndex)&&skinIndex>=0&&skinIndex<model.skins.length,'Invalid wardrobe skin');
    const profile=wardrobeProfile({...input,activity,style}),source=model.meshes.find(m=>m.skin===skinIndex&&m.count===13380);
    check(source,'Wardrobe requires the admitted complete source exterior');
    if(profile.style==='source'){receipts.push({actorIndex,skinIndex,...profile,meshes:[]});return}
    let lo=Infinity,hi=-Infinity;
    for(let v=0;v<source.count;v++){lo=Math.min(lo,source.position[v*3+1]);hi=Math.max(hi,source.position[v*3+1])}
    const height=hi-lo;check(height>.25&&height<2.6,'Unsupported clothing stature');
    const jointNames=model.skins[skinIndex].joints.map(n=>nameOf(model,n));
    const features=Array.from({length:source.count},(_,v)=>{
      const q={y:(source.position[v*3+1]-lo)/height,torso:0,arm:0,leg:0,footL:0,footR:0};
      for(let s=0;s<source.weightSets;s++)for(let k=0;k<4;k++){
        const w=source.weights[s][v*4+k];if(!w)continue;const name=jointNames[source.joints[s][v*4+k]];
        if(/^(root|pelvis|spine|breast|clavicle)/.test(name))q.torso+=w;
        if(/^(shoulder|upperarm)/.test(name))q.arm+=w;
        if(/^(upperleg|lowerleg)/.test(name))q.leg+=w;
        if(/^(foot|toe).*\.L$/.test(name))q.footL+=w;
        if(/^(foot|toe).*\.R$/.test(name))q.footR+=w;
      }
      return q;
    });
    const femininity=profile.presentation==='feminine';
    const palette={top:femininity?[.12,.27,.31,1]:[.10,.20,.34,1],bottom:[.045,.065,.09,1],swim:femininity?[.19,.075,.15,1]:[.035,.13,.20,1],shoe:[.06,.065,.075,1],romper:[.22,.34,.28,1]};
    const predicates={
      everyday_top:q=>q.y>.47&&q.y<.87&&(q.torso>.35||q.arm>.55),
      sport_top:q=>q.y>.48&&q.y<.87&&(q.torso>.35||q.arm>.72),
      sport_shorts:q=>q.y>.30&&q.y<.54&&(q.torso+q.leg>.35),
      trousers:q=>q.y>.065&&q.y<.54&&(q.torso+q.leg>.35),
      swim_trunks:q=>q.y>.32&&q.y<.54&&(q.torso+q.leg>.35),
      swimsuit:q=>q.y>.41&&q.y<.87&&(q.torso>.3||q.leg>.4),
      romper:q=>q.y>.23&&q.y<.88&&(q.torso+q.leg>.3||q.arm>.6),
      shoeL:q=>q.footL>.38,
      shoeR:q=>q.footR>.38
    };
    const kinds=[...profile.garments,...(profile.footwear==='barefoot'?[]:['shoeL','shoeR'])],actorMeshes=[];
    for(const kind of kinds){
      const predicate=predicates[kind],triangles=[];
      for(let t=0;t<source.indices.length;t+=3){const row=Array.from(source.indices.subarray(t,t+3));if(row.filter(v=>predicate(features[v])).length>=2)triangles.push(row)}
      check(triangles.length>0,'Clothing region is empty: '+kind);
      const isShoe=kind.startsWith('shoe'),color=isShoe?palette.shoe:kind==='romper'?palette.romper:kind.startsWith('swim')?palette.swim:kind.endsWith('top')?palette.top:palette.bottom;
      const id='wardrobe-'+actorIndex+'-'+kind;
      const part=partition(model,source,triangles,{id,color,offset:height*(isShoe?.0035:.0045),actorIndex,kind});
      meshes.push(part);actorMeshes.push({id,kind,vertices:part.count,triangles:triangles.length,offset_m:part.exportExtras.offset_m});
    }
    receipts.push({actorIndex,skinIndex,...profile,meshes:actorMeshes});
  });
  return {meshes,hiddenSourceMeshIndices,sourceApparelMeshIndices,receipt:{schema:'oneirifact.wardrobe-binding/v1',activity,
    selection_style:style,actors:receipts,source_body_rig_and_motion:'UNCHANGED',
    hidden_original_footwear:hiddenSourceMeshIndices.map(i=>({mesh_index:i,name:model.doc.nodes[model.meshes[i].node]?.name})),
    limits:['Fitted shells preserve all source skin influences; cloth drape, compression and garment collision are not simulated.',
      'Footwear is a fitted flat shell; tread, heel support, sole deformation and force response remain unqualified.',
      'Original study downloads retain their original appearance. The revised activity export includes these derived shells.']}};
}

/** The established binding stays removable. Actual pinned garments are the
 * default; the original region shells are an explicitly selected preview. */
export async function buildWardrobeBinding(model,actors,options={}){
  const style=options.style||'activity';check(WARDROBE_STYLES.includes(style),'Unknown wardrobe style');
  if(style==='source'||style==='shell'){
    const binding=buildWardrobe(model,actors,{...options,style:style==='shell'?'activity':'source'});
    binding.receipt.selection_style=style;binding.receipt.provider=style==='shell'?'EXPLICIT_SOURCE_SURFACE_PREVIEW':'IMMUTABLE_SOURCE_STUDY';
    if(style==='shell')for(const actor of binding.receipt.actors)actor.label='Surface shell preview · '+actor.label;
    return binding;
  }
  const {buildSourceWardrobe}=await import('./source-wardrobe-binding.js');return buildSourceWardrobe(model,actors,options);
}

/** Add clothing only to an export view; retain the original model separately. */
export function withWardrobeForExport(model,binding,{visible=true}={}){
  check(binding?.receipt?.schema==='oneirifact.wardrobe-binding/v1','Invalid wardrobe binding');
  check(typeof visible==='boolean','Clothing visibility must be explicit');
  const hidden=new Set(visible?binding.hiddenSourceMeshIndices:binding.sourceApparelMeshIndices),doc=copy(model.doc);
  doc.extras={...(doc.extras||{}),oneirifact_wardrobe:{...copy(binding.receipt),visible}};
  const masks=new Map(visible?(binding.bodyDisplayMasks||[]).map(m=>[m.meshIndex,m]):[]);
  const base=model.meshes.flatMap((mesh,i)=>{if(hidden.has(i))return [];const mask=masks.get(i);return [mask?{...mesh,displayIndices:mask.indices,bodyVisibility:mask.receipt}:mesh];});
  return {...model,doc,wardrobeReceipt:{...copy(binding.receipt),visible},meshes:[...base,...(visible?binding.meshes.filter(m=>!m.displayHidden):[])]};
}

/** Static Body Shape view uses the same source-weight region definitions.
 * Weights classify garment coverage only; the exported neutral model has no
 * invented skeleton or animation. Its positions are the caller's actual shape. */
export function createStaticWardrobeModel(positions,faces,rig,profile={}){
  check(positions?.length===13380*3&&faces?.length&&rig?.weights?.length===13380&&rig?.bones?.length===163,'Static clothing requires the verified human basis');
  const joints=Array.from({length:3},()=>new Uint16Array(13380*4)),weights=Array.from({length:3},()=>new Float32Array(13380*4));
  for(let v=0;v<13380;v++){
    check(rig.weights[v].length<=12,'Unexpected source influence count');
    rig.weights[v].forEach(([joint,weight],i)=>{joints[Math.floor(i/4)][v*4+i%4]=joint;weights[Math.floor(i/4)][v*4+i%4]=weight});
  }
  const normal=(p,i)=>MotionModel.prototype.normals(p,i),position=new Float32Array(positions),indices=new Uint32Array(faces);
  const source={node:0,skin:0,position,indices,normals:normal(position,indices),count:13380,joints,weights,weightSets:3,color:[.61,.69,.75,1]};
  const regionModel={doc:{nodes:[{name:'body'},...rig.bones.map(b=>({name:b.id}))]},meshes:[source],skins:[{joints:rig.bones.map((_,i)=>i+1)}],normals:normal};
  const binding=buildWardrobe(regionModel,[profile],{style:profile.style||'everyday',activity:profile.activity||'standing'});
  binding.meshes=binding.meshes.map(m=>({...m,skin:undefined,joints:[],weights:[],weightSets:0}));
  const body={...source,skin:undefined,joints:[],weights:[],weightSets:0};
  const model={doc:{asset:{version:'2.0'},scene:0,scenes:[{nodes:[0]}],nodes:[{name:'body'}]},rest:[{translation:[0,0,0],rotation:[0,0,0,1],scale:[1,1,1]}],meshes:[body],skins:[],animations:[],poseOverrides:new Map()};
  return {model,binding};
}
