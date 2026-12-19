import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {MotionModel} from '../../site/motion/motion-runtime.js';
import {loadAnatomyReference,bindAnatomy} from '../../site/motion/anatomy-motion.js';
import {compileDetailControls} from '../../site/human/detail-controls.js';
import {readMotionFixture} from '../../tests/motion_fixture.mjs';
const [dataset,out]=process.argv.slice(2);assert(['male','female'].includes(dataset));await fs.mkdir(out,{recursive:true});
const hash=x=>createHash('sha256').update(x instanceof ArrayBuffer?new Uint8Array(x):x).digest('hex');
const raw=async p=>{const b=await fs.readFile(p);return b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength)};
const root='site/anatomy/data',fetchImpl=async url=>({ok:true,arrayBuffer:()=>raw(path.join(root,new URL(url).pathname.split('/').at(-1)))});
const taxonomy=JSON.parse(await fs.readFile('site/human/anatomy-taxonomy.json','utf8')),catalog=JSON.parse(await fs.readFile(path.join(root,'catalog.json'),'utf8'));
const entry=catalog.datasets.find(d=>d.id===dataset),rule=taxonomy.datasets[dataset],inventoryBytes=await fs.readFile(path.join(root,path.basename(entry.inventory)));
assert.equal(hash(inventoryBytes),rule.inventory_sha256);const inv=JSON.parse(inventoryBytes),excluded=new Set(rule.excluded_from_adult_motion);
assert.equal(inv.length,rule.source_nodes);const rows=new Map(inv.filter(x=>!excluded.has(x.id)).map(x=>[x.id,x]));assert.equal(rows.size,rule.adult_motion_source_nodes);
const ref=await loadAnatomyReference(dataset,{catalogURL:'http://localhost/catalog.json',fetchImpl,taxonomy});assert.deepEqual([...ref.sourceIds].sort(),[...rows.keys()].sort());
const fixture=dataset==='male'?'r245-male185flat':'r245-female155flat',m=new MotionModel(await readMotionFixture('site/motion/data',fixture)),modelHash=hash(m.buffer);
const clear=()=>{m.setPoseOverrides(new Map());m.pose('standing',0)};clear();
const bind=bindAnatomy(m,ref,{modelHash}),loc=new Map();
for(const mesh of bind.meshes)for(const part of mesh.parts){assert(!loc.has(part.id));loc.set(part.id,{mesh,part})}
assert.deepEqual([...loc.keys()].sort(),[...rows.keys()].sort());
const pats={
 lung:/\b(lung|pulmonary lobe|bronchus|bronchi|bronchiole)\b/,
 diaphragm:/\b(diaphragm|diaphragmatic muscle)\b/,
 thoracic_driver:/\b(intercostal muscle|intercostal muscles|rib|ribs|sternum)\b/,
 trachea:/\b(trachea|tracheal cartilage)\b/,
 laryngeal_cartilage:/\b(larynx|thyroid cartilage|cricoid cartilage|arytenoid cartilage|corniculate cartilage|cuneiform cartilage)\b/,
 glottal_tissue:/\b(vocal fold|vocal folds|vocal cord|vocal cords|vocal ligament|vocalis|glottis)\b/,
 laryngeal_muscle:/\b(cricothyroid|cricoarytenoid|thyroarytenoid|arytenoid muscle|interarytenoid)\b/,
 epiglottis:/\b(epiglottis|epiglottic cartilage)\b/,
 pharynx:/\b(pharynx|oropharynx|nasopharynx|laryngopharynx|hypopharynx|pharyngeal constrictor)\b/,
 nose_sinuses:/\b(nasal cavity|nostril|nasal concha|nasal septum|paranasal sinus|maxillary sinus|frontal sinus|sphenoidal sinus|ethmoidal sinus)\b/,
 velum:/\b(soft palate|velum|uvula|levator veli palatini|tensor veli palatini|palatopharyngeus)\b/,
 palate:/\b(hard palate|palatine bone)\b/,
 tongue:/\b(tongue|genioglossus|hyoglossus|styloglossus|palatoglossus)\b/,
 hyoid_floor:/\b(hyoid|mylohyoid|geniohyoid|digastric|stylohyoid|thyrohyoid|sternohyoid|omohyoid)\b/,
 jaw_mastication:/\b(mandible|maxilla|masseter|temporalis|medial pterygoid|lateral pterygoid|temporomandibular)\b/,
 lip_cheek:/\b(lip|lips|orbicularis oris|buccinator|cheek)\b/,
 dentition:/\b(tooth|teeth|incisor|molar|premolar|gingiva)\b/,
 salivary:/\b(salivary|parotid gland|submandibular gland|sublingual gland)\b/,
 esophageal:/\b(esophagus|oesophagus|esophageal sphincter|oesophageal sphincter|cricopharyngeus)\b/,
 neural:/\b(vagus nerve|hypoglossal nerve|glossopharyngeal nerve|trigeminal nerve|phrenic nerve|recurrent laryngeal nerve|superior laryngeal nerve)\b/
};
const norm=s=>s.normalize('NFKC').toLowerCase().replace(/[_-]+/g,' ').replace(/\s+/g,' ');
const groups=Object.fromEntries(Object.keys(pats).map(k=>[k,[]]));
for(const [id,r] of rows){assert(Array.isArray(r.names));for(const [g,re] of Object.entries(pats)){const names=r.names.filter(n=>re.test(norm(n)));if(!names.length)continue;const {mesh,part}=loc.get(id);groups[g].push({id,matched_names:names,source_category:r.category,triangles:part.indexCount/3,vertex_count:part.vertexCount,attachment_method:part.attachment?.method||null,joint:part.attachment?.jointName||null,skinning_mode:part.skinningMode||mesh.skinningMode||null})}}
const selected=[...new Set(Object.values(groups).flat().map(x=>x.id))].sort();assert(selected.length>0);
function sample(id){const {mesh,part}=loc.get(id);const p=mesh.position,pal=m.palettes[mesh.skin],o=new Float64Array(part.vertexCount*3);
for(let j=0;j<part.vertexCount;j++){const v=part.firstVertex+j,x=p[v*3],y=p[v*3+1],z=p[v*3+2];for(let set=0;set<mesh.weights.length;set++)for(let k=0;k<4;k++){const w=mesh.weights[set][v*4+k],i=mesh.joints[set][v*4+k]*16;if(w>0)for(let r=0;r<3;r++)o[j*3+r]+=w*(pal[i+r]*x+pal[i+4+r]*y+pal[i+8+r]*z+pal[i+12+r]);}}
assert(o.every(Number.isFinite));return o}
const baseline=new Map(selected.map(id=>[id,sample(id)]));const ext=m.meshes.findIndex(x=>x.skin===0);assert(ext>=0);const h=hash(m.vertices(ext));
const poses=[];for(const [name,ctl] of [['jaw',{jawOpenDeg:20}],['tongue',{faceUnits:{TongueOut:.4,TongueUp:.2,JawDrop:.25}}],['pucker',{faceUnits:{LipsKiss:.65}}]]){clear();const c=compileDetailControls(m,ctl);m.setPoseOverrides(c.overrides,c.receipt);m.pose('standing',0);
const changes=selected.map(id=>{const a=baseline.get(id),b=sample(id);let max=0;for(let i=0;i<a.length;i+=3)max=Math.max(max,Math.hypot(a[i]-b[i],a[i+1]-b[i+1],a[i+2]-b[i+2]));return {id,max_displacement_m:max}});
poses.push({name,exterior_changed:hash(m.vertices(ext))!==h,changes,moved:changes.filter(x=>x.max_displacement_m>1e-6).length});clear();assert.equal(hash(m.vertices(ext)),h);for(const id of selected)assert.equal(hash(sample(id)),hash(baseline.get(id)))}
assert.equal(hash(m.buffer),modelHash);
const report={scope:'ACTUAL_SOURCE_AERODIGESTIVE_ATLAS_CENSUS_LUMEN_HELD',dataset,fixture,modelHash,inventory_sha256:hash(inventoryBytes),source_pins:ref.sourcePins,unique_candidates:selected.length,groups:Object.fromEntries(Object.entries(groups).map(([k,v])=>[k,{status:v.length?'NAME_MATCH_GEOMETRY_NOT_BOUNDARY_REGISTRATION':'NO_MATCH_NOT_PROOF_OF_ABSENCE',candidates:v}])),poses,limits:['Name-match candidates may be vascular or regional, not admitted semantic airway wall patches. No inferred lumen, correct closure, physiology or causal muscle motion.','Current display attachment and sampled mask controls, not actual internal deformation solve. Source data not exported.']};
await fs.writeFile(path.join(out,'receipt.json'),JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify({scope:report.scope,dataset,unique_candidates:selected.length,counts:Object.fromEntries(Object.entries(groups).map(([k,v])=>[k,v.length])),poses:poses.map(({changes,...p})=>p)}));
