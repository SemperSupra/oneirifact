/* Typed source-layout recipes. This module places preserved component geometry;
 * it is not a replacement solid evaluator or a physical connection solver. */
export const REQUEST_SCHEMA='oneirifact.construction-request/v1';
export const RESULT_SCHEMA='oneirifact.construction-result/v1';
export const CONTRACT=Object.freeze({
  schema:REQUEST_SCHEMA,
  recipes:{
    brick_bridge:{parameters:{courses:{type:'integer',minimum:1,maximum:6,default:3},pier_spacing_studs:{type:'integer',enum:[4,6],default:6}}},
    log_cabin:{parameters:{courses:{type:'integer',enum:[4,6,8,10,12],default:8}}},
    rod_hub_frame:{parameters:{scale:{type:'number',minimum:0.5,maximum:2,default:1}}}
  },
  length_unit:'m',rotation_unit:'degrees',rotation_order:'XYZ',composition_mode:'scene_assembly',
  geometry_changes:'Instance layout and positive uniform scale only; original part geometry is preserved.',
  native_execution:'Use the native API for canonical revision and meshing receipts.'
});
const clone=value=>JSON.parse(JSON.stringify(value));
function fail(message){throw new TypeError(message);}
function object(value,label){if(!value||typeof value!=='object'||Array.isArray(value))fail(label+' must be an object');}
function keys(value,allowed,label){object(value,label);for(const key of Object.keys(value))if(!allowed.includes(key))fail(label+' has unsupported key '+key);}
export function normalizeRequest(request){
  keys(request,['schema','recipe_id','parameters'],'request');
  if(request.schema!==REQUEST_SCHEMA)fail('Unsupported construction request schema');
  if(!Object.hasOwn(CONTRACT.recipes,request.recipe_id))fail('Unknown construction recipe');
  const recipe=CONTRACT.recipes[request.recipe_id],parameters=Object.hasOwn(request,'parameters')?request.parameters:{};
  keys(parameters,Object.keys(recipe.parameters),'parameters');
  const normalized={};
  for(const [key,rule] of Object.entries(recipe.parameters)){
    const value=Object.hasOwn(parameters,key)?parameters[key]:rule.default;
    if(typeof value!=='number'||!Number.isFinite(value))fail(key+' must be a finite number');
    if(rule.type==='integer'&&!Number.isInteger(value))fail(key+' must be an integer');
    if(rule.enum&&!rule.enum.includes(value))fail(key+' is outside the supported choices');
    if(rule.minimum!==undefined&&value<rule.minimum||rule.maximum!==undefined&&value>rule.maximum)fail(key+' is outside the supported range');
    normalized[key]=value;
  }
  return {schema:REQUEST_SCHEMA,recipe_id:request.recipe_id,parameters:normalized};
}
export function defaultRequest(recipe_id){return normalizeRequest({schema:REQUEST_SCHEMA,recipe_id,parameters:{}});}
function canonical(value){if(Array.isArray(value))return '['+value.map(canonical).join(',')+']';if(value&&typeof value==='object')return '{'+Object.keys(value).sort().map(key=>JSON.stringify(key)+':'+canonical(value[key])).join(',')+'}';return JSON.stringify(value);}
export function requestFromSavedSource(input,baseline){
  object(input,'saved source');
  if(input.schema===REQUEST_SCHEMA)return normalizeRequest(input);
  if(input.schema!=='oneirifact.construction-source-bundle/v1')fail('Unsupported saved source schema');
  const result=compileRecipe(input.request,baseline);
  if(canonical(input.scene)!==canonical(result.scene)||canonical(input.components)!==canonical(result.components))
    fail('This file changes component geometry or placements outside the bounded recipe. Rebuild it with the native service; no source edits were imported.');
  return result.request;
}
function part(template,id,translation,rotation=template.transform.rotation,scale=template.transform.scale){
  return {...clone(template),id,transform:{translation:[...translation],rotation:[...rotation],scale}};
}
function ensureBaseline(baseline,id){
  object(baseline,'baseline');const scene=baseline.scene;
  if(scene?.schema!=='oneirifact.scene/v0.1'||scene.id!==id||scene.composition_mode!=='scene_assembly')fail('Baseline scene identity mismatch');
  if(!Array.isArray(scene.instances)||!scene.instances.length||scene.instances.length>32)fail('Invalid baseline instances');
  const ids=new Set();
  for(const p of scene.instances){
    if(ids.has(p.id))fail('Duplicate baseline instance');ids.add(p.id);
    if(p.composition_mode!=='scene_assembly'||!/^sha256:[a-f0-9]{64}$/.test(p.definition_hash))fail('Baseline lacks a pinned component');
    if(!baseline.components?.[p.definition_id])fail('Baseline component unavailable');
    if(!p.transform||p.transform.translation?.length!==3||p.transform.rotation?.length!==3||
       ![...p.transform.translation,...p.transform.rotation,p.transform.scale].every(Number.isFinite)||p.transform.scale<=0)fail('Invalid baseline transform');
  }
  return scene;
}
export function compileRecipe(request,baseline){
  const normalized=normalizeRequest(request),id=normalized.recipe_id,source=ensureBaseline(baseline,id),p=normalized.parameters;
  const base=new Map(source.instances.map(i=>[i.id,i]));
  const get=key=>{if(!base.has(key))fail('Missing source part '+key);return base.get(key);};
  let instances,dimensions,steps;
  if(id==='brick_bridge'){
    instances=[];const h=.0096,pitch=.008,halfSpacing=p.pier_spacing_studs*pitch/2;
    for(const [side,sign] of [['left',-1],['right',1]])for(let course=0;course<p.courses;course++)
      instances.push(part(get('pier_'+side+'_0'),'pier_'+side+'_'+course,[sign*halfSpacing,0,.0048+course*h]));
    instances.push(part(get('bridge_deck'),'bridge_deck',[0,0,.0048+p.courses*h]));
    for(const [i,x] of [-.024,0,.024].entries())instances.push(part(get('parapet_'+(7+i)),'parapet_'+(7+i),[x,0,.0048+(p.courses+1)*h]));
    dimensions={width:.0638,depth:.0158,height:(p.courses+2)*h+.0018,opening:2*halfSpacing-.0158};
    steps=[{title:'Build the two piers',description:`Stack ${p.courses} blocks on each pier, ${p.pier_spacing_studs} studs apart.`,instance_ids:instances.filter(x=>x.id.startsWith('pier_')).map(x=>x.id)},
      {title:'Seat the spanning beam',description:'Align the underside with the two piers.',instance_ids:['bridge_deck']},
      {title:'Add the three parapet blocks',description:'Use the existing stud grid on top of the beam.',instance_ids:['parapet_7','parapet_8','parapet_9']}];
  }else if(id==='log_cabin'){
    instances=[];
    for(let course=0;course<p.courses;course++){
      const z=.004+course*.004;
      if(course%2===0){instances.push(part(get('back_0'),'back_'+course,[0,.024,z]));if(course===0)instances.push(clone(get('front_sill')));}
      else for(const [side,sign] of [['left',-1],['right',1]])instances.push(part(get('side_'+side+'_1'),'side_'+side+'_'+course,[sign*.024,0,z]));
    }
    for(const side of ['left','right']){const roof=get('roof_'+side),xyz=[...roof.transform.translation];xyz[2]+=(p.courses-8)*.004;instances.push(part(roof,roof.id,xyz));}
    const angle=Math.PI/6,ridge=.004*p.courses+.004+.024*Math.tan(angle)+.0015/Math.cos(angle);
    dimensions={width:.038*2*Math.cos(angle)+.003*Math.sin(angle),depth:.072,height:ridge+.0015*Math.cos(angle),wall_height:.004*p.courses+.004};
    steps=[{title:'Lay the sill and rear beam',description:'The front remains open.',instance_ids:['front_sill','back_0']},
      {title:'Alternate the wall courses',description:`Use ${p.courses} half-height courses with perpendicular notch axes.`,instance_ids:instances.filter(x=>x.definition_id==='notched_log'&&!['front_sill','back_0'].includes(x.id)).map(x=>x.id)},
      {title:'Place the pitched roof',description:'The panels keep their original thirty-degree pitch.',instance_ids:['roof_left','roof_right']}];
  }else{
    instances=source.instances.map(instance=>part(instance,instance.id,instance.transform.translation.map(v=>v*p.scale),instance.transform.rotation,instance.transform.scale*p.scale));
    dimensions={width:.072*p.scale,depth:(.060*Math.sqrt(3)/2+.012)*p.scale,height:(.012+.060*Math.sqrt(2/3))*p.scale,edge_length:.060*p.scale};
    steps=[{title:'Assemble the triangular base',description:'Use the three lower hubs and three horizontal struts.',instance_ids:['hub_0','hub_1','hub_2','rod_0_1','rod_0_2','rod_1_2']},
      {title:'Insert the rising struts',description:'Preserve each declared rod-to-socket axis.',instance_ids:['rod_0_3','rod_1_3','rod_2_3']},
      {title:'Seat the apex hub',description:'Uniform scaling changes all parts and spacing together.',instance_ids:['hub_3']}];
  }
  if(instances.length>32||new Set(instances.map(x=>x.id)).size!==instances.length)fail('Expanded scene instance budget or identity failure');
  const counts=new Map();for(const instance of instances){const row=counts.get(instance.definition_id)||{definition_id:instance.definition_id,definition_hash:instance.definition_hash,count:0};row.count++;counts.set(instance.definition_id,row);}
  const bom=[...counts.values()].sort((a,b)=>a.definition_id.localeCompare(b.definition_id));
  return {schema:RESULT_SCHEMA,request:normalized,scene:{...clone(source),instances},components:clone(baseline.components),bom,steps,
    dimensions_m:dimensions,dimension_scope:'Nominal source dimensions; display mesh bounds and physical fit are separate.',
    checks:{source_layout:'PASS_BOUNDED_RECIPE',geometry:'PRESERVED_COMPONENT_MESHES',mesh_clearance:'NOT_QUALIFIED',physical_fit:'NOT_QUALIFIED'},
    authority:'Browser layout preview; canonical revisions and native evaluation require the native API.'};
}
export function partLabel(identity){
  let m;if((m=/^pier_(left|right)_(\d+)$/.exec(identity)))return `${m[1]==='left'?'Left':'Right'} pier · course ${Number(m[2])+1}`;
  if((m=/^back_(\d+)$/.exec(identity)))return `Rear beam · course ${Number(m[1])+1}`;
  if((m=/^side_(left|right)_(\d+)$/.exec(identity)))return `${m[1]==='left'?'Left':'Right'} wall · course ${Number(m[2])+1}`;
  if((m=/^parapet_([789])$/.exec(identity)))return ['Left parapet','Centre parapet','Right parapet'][Number(m[1])-7];
  if((m=/^rod_(\d)_(\d)$/.exec(identity)))return `Strut · hub ${Number(m[1])+1} to ${Number(m[2])+1}`;
  if((m=/^hub_(\d)$/.exec(identity)))return `Hub ${Number(m[1])+1}${m[1]==='3'?' · apex':''}`;
  return identity.replaceAll('_',' ').replace(/^./,c=>c.toUpperCase());
}
export function partGroups(result){
  const groups=new Map();
  for(const p of result.scene.instances){const group=p.id.startsWith('pier_')?'Piers':p.id.startsWith('parapet')?'Parapets':p.id==='bridge_deck'?'Spanning beam':p.id.startsWith('roof_')?'Roof':p.definition_id==='notched_log'?'Notched beams':p.id.startsWith('hub_')?'Socket hubs':'Struts';
    if(!groups.has(group))groups.set(group,[]);groups.get(group).push(p);}
  return [...groups].map(([name,parts])=>({name,parts}));
}
