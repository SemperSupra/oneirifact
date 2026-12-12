/* Actual pinned atlas / source-rig craniofacial audit.
 * Name patterns are discovery candidates, not ontology admission, anatomical
 * completeness or validated segmentation. Inspect source IDs individually.
 * Observed part motion uses the existing display binding, NOT a new solver.
 */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {loadAnatomyReference,bindAnatomy} from '../site/motion/anatomy-motion.js';
import {compileDetailControls,withAnatomicalGaze} from '../site/human/detail-controls.js';
import {readMotionFixture} from './motion_fixture.mjs';
const [dataset,out='craniofacial-evidence']=process.argv.slice(2);
assert(['male','female'].includes(dataset));await fs.mkdir(out,{recursive:true});
const hash=x=>createHash('sha256').update(x instanceof ArrayBuffer?new Uint8Array(x):x).digest('hex');
const raw=async p=>{const b=await fs.readFile(p);return b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength)};
const root='site/anatomy/data';
const fetchImpl=async url=>({ok:true,arrayBuffer:()=>raw(path.join(root,new URL(url).pathname.split('/').at(-1)))});
const taxonomy=JSON.parse(await fs.readFile('site/human/anatomy-taxonomy.json','utf8'));
const catalog=JSON.parse(await fs.readFile(path.join(root,'catalog.json'),'utf8'));
const entry=catalog.datasets.find(d=>d.id===dataset),rule=taxonomy.datasets[dataset];
const inventoryBytes=await fs.readFile(path.join(root,path.basename(entry.inventory)));
assert.equal(hash(inventoryBytes),rule.inventory_sha256);
const inventory=JSON.parse(inventoryBytes),excluded=new Set(rule.excluded_from_adult_motion);
assert.equal(inventory.length,rule.source_nodes);
const rows=new Map(inventory.filter(x=>!excluded.has(x.id)).map(x=>[x.id,x]));
assert.equal(rows.size,rule.adult_motion_source_nodes);
const patterns={
 cranial_facial_bones:[/\b(skull|cranium|cranial bone|frontal bone|parietal bone|occipital bone|temporal bone|sphenoid|ethmoid|zygomatic bone|maxilla|mandible|nasal bone|lacrimal bone|palatine bone|vomer|hyoid|cervical vertebra|cervical vertebrae)\b/],
 cranial_sutures_tmj:[/\b(suture of skull|cranial suture|coronal suture|sagittal suture|lambdoid suture|temporomandibular|articular disc of mandible|mandibular condyle)\b/],
 mimetic_muscle:[/\b(orbicularis oris|orbicularis oculi|zygomaticus|buccinator|risorius|frontalis|occipitofrontalis|corrugator supercilii|depressor anguli oris|depressor labii inferioris|levator labii superioris|levator anguli oris|mentalis|procerus|nasalis|platysma|auricularis)\b/],
 masticatory_muscle:[/\b(masseter|temporalis|medial pterygoid|lateral pterygoid)\b/],
 tongue_and_floor:[/\b(tongue|genioglossus|hyoglossus|styloglossus|palatoglossus|mylohyoid|geniohyoid|digastric)\b/],
 dentition_periodontium:[/\b(tooth|teeth|incisor|canine tooth|premolar|molar|gingiva|periodontal|cementum|dentin|dentine|enamel|dental pulp)\b/],
 lips_palate_salivary:[/\b(lip|lips|hard palate|soft palate|uvula|parotid|submandibular gland|sublingual gland|salivary)\b/],
 ocular_globe:[/\b(eyeball|sclera|iris|cornea|retina|choroid|vitreous|pupil|lens of eye|lens of eyeball|ciliary body)\b/],
 ocular_support_lid:[/\b(eyelid|upper lid|lower lid|extraocular|orbital fat|orbital septum|tarsal plate|lacrimal|levator palpebrae|superior rectus|inferior rectus|medial rectus|lateral rectus|superior oblique|inferior oblique|optic nerve|ciliary muscle)\b/],
 nasal_airway_cartilage:[/\b(nose|nasal|nostril|alar cartilage|septal cartilage|paranasal|maxillary sinus|frontal sinus|sphenoidal sinus|ethmoidal sinus|nasopharynx)\b/],
 pharynx_larynx:[/\b(pharynx|pharyngeal|larynx|laryngeal|vocal fold|vocal cord|epiglottis|thyroid cartilage|cricoid|arytenoid|trachea)\b/],
 ear_auditory:[/\b(pinna|auricle of ear|external ear|middle ear|inner ear|ear canal|auditory canal|auditory ossicle|malleus|incus|stapes|cochlea|vestibular|tympanic|semicircular canal|auricular cartilage|eustachian)\b/],
 brain_brainstem:[/\b(brain|brainstem|brain stem|cerebrum|cerebral cortex|cerebellum|medulla oblongata|midbrain|pons|thalamus|hypothalamus|hippocampus|basal ganglia)\b/],
 cranial_nerves:[/\b(cranial nerve|facial nerve|trigeminal|oculomotor|trochlear nerve|abducens|hypoglossal|glossopharyngeal|vagus|vestibulocochlear|optic nerve|olfactory nerve|chorda tympani|buccal nerve|zygomatic nerve|infraorbital nerve)\b/],
 facial_fat_skin_fascia:[/\b(buccal fat|orbital fat|facial fat|fat pad of cheek|superficial musculoaponeurotic|smas|facial fascia|parotid fascia|skin of face|skin of head|dermis of face|epidermis of face|retaining ligament|malar fat)\b/],
 facial_vascular_lymph:[/\b(facial artery|facial vein|angular artery|angular vein|superficial temporal artery|superficial temporal vein|maxillary artery|ophthalmic artery|ophthalmic vein|lingual artery|lingual vein|external carotid|internal carotid|cervical lymph|submandibular lymph|parotid lymph)\b/]
};
const normalize=s=>s.normalize('NFKC').toLowerCase().replace(/[_-]+/g,' ').replace(/\s+/g,' ');
const byGroup=Object.fromEntries(Object.keys(patterns).map(k=>[k,[]]));
for(const row of rows.values()){
 assert(Array.isArray(row.names)&&row.names.every(s=>typeof s==='string'));
 for(const [group,ps] of Object.entries(patterns)){
  const matched=row.names.filter(s=>ps.some(p=>p.test(normalize(s))));
  if(matched.length)byGroup[group].push({id:row.id,names:row.names,matched,source_category:row.category,source_triangles:row.triangles});
 }
}
assert(Object.values(byGroup).some(g=>g.length>0),'Expected source anatomy candidates');
const reference=await loadAnatomyReference(dataset,{catalogURL:'http://localhost/catalog.json',fetchImpl,taxonomy});
assert.deepEqual([...reference.sourceIds].sort(),[...rows.keys()].sort());
const id=dataset==='male'?'r245-male185flat':'r245-female155flat';
const model=new MotionModel(await readMotionFixture('site/motion/data',id)),modelHash=hash(model.buffer);
model.setPoseOverrides(new Map());model.pose('standing',0);
const binding=bindAnatomy(model,reference,{modelHash});
const locations=new Map();
for(const mesh of binding.meshes)for(const part of mesh.parts){assert(!locations.has(part.id));locations.set(part.id,{mesh,part})}
assert.deepEqual([...locations.keys()].sort(),[...rows.keys()].sort());
const selected=[...new Set(Object.values(byGroup).flatMap(g=>g.map(x=>x.id)))].sort();
assert(selected.length>0);
function position(mesh,v){
 const p=mesh.position,j=3*v,x=p[j],y=p[j+1],z=p[j+2],palette=model.palettes[mesh.skin],out=[0,0,0];
 for(let k=0;k<4;k++){
   const w=mesh.weights[0][v*4+k],i=mesh.joints[0][v*4+k]*16;
   if(w>0)for(let r=0;r<3;r++)out[r]+=w*(palette[i+r]*x+palette[i+4+r]*y+palette[i+8+r]*z+palette[i+12+r]);
 }
 assert(out.every(Number.isFinite));return out;
}
function samplePart(mesh,part){
 const n=part.vertexCount,first=part.firstVertex,p=new Float64Array(n*3);
 for(let v=0;v<n;v++)p.set(position(mesh,first+v),v*3);
 return p;
}
const baseline=new Map(selected.map(id=>{const {mesh,part}=locations.get(id);return [id,samplePart(mesh,part)]}));
const sourceBufferHash=hash(model.buffer);
const exteriorIndex=model.meshes.findIndex(x=>x.skin===0);assert(exteriorIndex>=0);
const exteriorHash=hash(model.vertices(exteriorIndex));
const controls=[
 ['smile',{expression:'smile',expressionStrength:.7}],
 ['blink',{leftBlink:1,rightBlink:1}],
 ['jaw-open',{jawOpenDeg:20}],
 ['lip-pucker',{faceUnits:{LipsKiss:.65}}],
 ['tongue',{faceUnits:{TongueOut:.4,TongueUp:.2,JawDrop:.25}}],
 ['gaze',{leftEyeYawDeg:15,rightEyeYawDeg:-15,leftEyePitchDeg:5,rightEyePitchDeg:5}]
];
const dist=(p,a,b)=>Math.hypot(p[a*3]-p[b*3],p[a*3+1]-p[b*3+1],p[a*3+2]-p[b*3+2]);
const observations=[];
for(const [name,ctl] of controls){
 model.setPoseOverrides(new Map());model.pose('standing',0);
 const compiled=compileDetailControls(model,ctl);
 model.setPoseOverrides(compiled.overrides,compiled.receipt);
 model.pose('standing',0);
 const current=name==='gaze'?withAnatomicalGaze(binding,{0:ctl}):binding;
 const now=new Map(current.meshes.flatMap(mesh=>mesh.parts.map(part=>[part.id,{mesh,part}])));
 const result=[];
 for(const id of selected){
   const {mesh,part}=now.get(id),a=baseline.get(id),b=samplePart(mesh,part);
   assert.equal(a.length,b.length);
   let max=0,moved=0,edgeMax=0,edgeCount=0,maxEdgeRatioDelta=0;
   for(let v=0;v<a.length;v+=3){const d=Math.hypot(a[v]-b[v],a[v+1]-b[v+1],a[v+2]-b[v+2]);max=Math.max(max,d);if(d>1e-6)moved++}
   // All indexed triangle edges for selected source parts. Repeated edges
   // counted as triangle-edge occurrences, not unique edges.
   const first=part.firstVertex,ix=mesh.indices;
   for(let k=part.firstIndex;k<part.firstIndex+part.indexCount;k+=3){
     const u=ix[k]-first,v=ix[k+1]-first,w=ix[k+2]-first;
     for(const [x,y] of [[u,v],[v,w],[w,u]]){
       assert(x>=0&&y>=0&&x<a.length/3&&y<a.length/3);
       const l=dist(a,x,y);if(l<1e-7)continue;const q=dist(b,x,y),delta=Math.abs(q-l);
       edgeMax=Math.max(edgeMax,delta);maxEdgeRatioDelta=Math.max(maxEdgeRatioDelta,delta/l);edgeCount++;
     }
   }
   result.push({id,moved_vertices_gt_1um:moved,max_displacement_m:max,max_triangle_edge_length_change_m:edgeMax,max_relative_edge_change:maxEdgeRatioDelta,triangle_edge_occurrences:edgeCount,attachment_method:part.attachment?.method||null,joint:part.attachment?.jointName||null,skinning_mode:part.skinningMode||mesh.skinningMode||null});
 }
 const posed=model.vertices(exteriorIndex);const posedHash=hash(posed);
 model.pose('standing',0);assert.equal(hash(model.vertices(exteriorIndex)),posedHash);
 model.setPoseOverrides(new Map());model.pose('standing',0);assert.equal(hash(model.vertices(exteriorIndex)),exteriorHash);
 assert.equal(hash(model.buffer),sourceBufferHash);
 observations.push({pose:name,controls:ctl,exterior_changed:posedHash!==exteriorHash,parts:result,summary:{selected:result.length,moved:result.filter(r=>r.max_displacement_m>1e-6).length,shape_change_gt_1um:result.filter(r=>r.max_triangle_edge_length_change_m>1e-6).length}});
}
for(const id of selected){const {mesh,part}=locations.get(id);assert.equal(hash(samplePart(mesh,part)),hash(baseline.get(id)),'Reset must preserve exact baseline component sample '+id)}
const groups=Object.fromEntries(Object.entries(byGroup).map(([k,v])=>[k,{candidate_count:v.length,status:v.length?'NAME_MATCH_GEOMETRY_PRESENT_NOT_COMPLETENESS':'NO_NAME_MATCH_IN_SELECTED_CORPUS_NOT_PROOF_OF_ABSENCE',candidates:v.map(x=>({...x,attachment:locations.get(x.id).part.attachment,skinning_mode:locations.get(x.id).part.skinningMode||locations.get(x.id).mesh.skinningMode||null}))}]));
const report={schema:'oneirifact.rdte.craniofacial-source-audit/v1',dataset,source_fixture:id,source_model_sha256:modelHash,source_inventory_sha256:hash(inventoryBytes),source_pins:reference.sourcePins,source_total:rows.size,selected_unique_ids:selected.length,groups,observations,limits:['Name-match groups may include regions, synonyms or partial/aggregate surfaces; membership overlaps and no match does not prove absence.','Current registered display bindings are not subject-specific volume anatomy, force or physiological mechanics.','One adult source rig per configuration; standing sampled mask poses only; gaze is rigid anatomical reference display.','Part edge length change measures geometric shape response, not material strain or clinical correctness. No nerve activation, muscle contraction, contact or injury simulation accepted.']};
await fs.writeFile(path.join(out,'receipt.json'),JSON.stringify(report,null,2)+'\n');
console.log(JSON.stringify({dataset,source_total:rows.size,selected_unique_ids:selected.length,groups:Object.fromEntries(Object.entries(groups).map(([k,v])=>[k,v.candidate_count])),observations:observations.map(o=>({pose:o.pose,exterior_changed:o.exterior_changed,...o.summary})),limits:report.limits}));
