/* Reproduce the bounded, reviewed R259 source-interface map.
 * The admitted source ID list below is deliberate. Exact coincidence supplies
 * a transport witness, not a claim that two arbitrary tissues should be welded.
 */
import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {loadAnatomyReference} from '../site/motion/anatomy-motion.js';

const vascularIds=[337,378,379,453,466,467,468,471,472,476,478,479,540,629,806,807,808,879,880];
const ductIds=[362,944];
const rigidCompartments=[
  {id:'LEFT_SUPEROMEDIAL_LIVER_PARTITION',sourceNumbers:[571,572],joint:'spine03',hostNumber:571},
  {id:'LIVER_LIGAMENT_REFERENCE_ASSOCIATION',sourceNumbers:[581,926],joint:'spine03',hostNumber:581},
  {id:'SOURCE_TONGUE_PARTITIONS',sourceNumbers:[387,428,726,945],joint:'neck03',hostNumber:387}
];
const respiratoryIds=[441,442,443,444,445,449,450,524,525,526,527,530,531,545,547,548,549,550,551,554,555,558,559,560,561,568,569,570,582,583,795,796,797,798,801,802,813,814,815,816,817,818,820,821,822,823,824,827,828,829,830,836,837,838];
const [directory='site/anatomy/data',output='site/human/anatomy-continuity-map.js']=process.argv.slice(2);
const taxonomy=JSON.parse(await fs.readFile(new URL('../site/human/anatomy-taxonomy.json',import.meta.url)));
const fetchImpl=async url=>{const b=await fs.readFile(path.join(directory,new URL(url).pathname.split('/').at(-1)));return {ok:true,arrayBuffer:async()=>b.buffer.slice(b.byteOffset,b.byteOffset+b.length)}};
const reference=await loadAnatomyReference('female',{fetchImpl,catalogURL:'http://localhost/catalog.json',taxonomy});
const rows=reference.layers.flatMap(layer=>layer.parts.map(part=>({part,layer}))),selected=new Map(),points=new Map();
for(const row of rows){const number=Number(row.part.id.match(/^hra_(\d+)_/)?.[1]),compartment=rigidCompartments.find(c=>c.sourceNumbers.includes(number)),system=vascularIds.includes(number)?'vascular':respiratoryIds.includes(number)?'respiratory':ductIds.includes(number)?'digestive':null;if(system||compartment){if(system)assert.equal(row.part.primarySystem,system);selected.set(row.part.id,{...row,compartment})}}
assert.equal(selected.size,83);
// Include all sources in this search. A newly introduced seam to an unreviewed
// source must fail reproduction instead of silently expanding the allowlist.
for(const {part,layer} of rows)for(let v=0;v<part.vertexCount;v++){
  const xyz=Array.from(layer.positions.subarray((part.firstVertex+v)*3,(part.firstVertex+v)*3+3)),key=xyz.join(',');
  let entry=points.get(key);if(!entry){entry=new Map();points.set(key,entry)}if(!entry.has(part.id))entry.set(part.id,v);
}
const seams=new Map();for(const entry of points.values()){
  const ids=[...entry.keys()].sort();if(!ids.some(id=>selected.has(id)))continue;
  if(ids.length>1)assert(ids.every(id=>selected.has(id)),'Reviewed source group has an unreviewed coincident boundary: '+ids.join(' / '));
  for(let a=0;a<ids.length;a++)for(let b=a+1;b<ids.length;b++){
    const key=ids[a]+'|'+ids[b];if(!seams.has(key))seams.set(key,{sourceIds:[ids[a],ids[b]],matches:[]});seams.get(key).matches.push([entry.get(ids[a]),entry.get(ids[b])]);
  }
}
assert.equal(seams.size,112);
const parts=Object.fromEntries([...selected].sort(([a],[b])=>a.localeCompare(b)).map(([id,{part,layer,compartment}])=>[id,{mode:compartment?'RIGID_COMPONENT':'REVIEWED_AXIAL_LBS',compartment:compartment?.id||null,rigidJoint:compartment?.joint||null,hostSourceId:compartment?[...selected.keys()].find(id=>Number(id.match(/^hra_(\d+)_/)?.[1])===compartment.hostNumber):null,sourceNames:part.names,sourceGeometrySha256:part.sourceGeometrySha256||layer.sha256,vertexCount:part.vertexCount,indexCount:part.indexCount,field:compartment?'RIGID_SOURCE_COMPARTMENT':'TRUNK_AXIAL',sourceSystem:part.sourceSystem,reviewedSystem:part.primarySystem}]));
const sourceSeams=[...seams.values()].sort((a,b)=>a.sourceIds.join('|').localeCompare(b.sourceIds.join('|'))).map(pair=>({...pair,matches:pair.matches.sort((a,b)=>a[0]-b[0]||a[1]-b[1])}));
const map={schema:'oneirifact.reviewed-source-continuity-map/v1',sourceInventorySha256:taxonomy.datasets.female.inventory_sha256,sourceArchiveSha256:reference.sourcePins.archive_sha256,scope:'83 explicit female source structures: 75 axial-blended parts (19 trunk/pelvic vessels, 54 lung/hilar/bronchial partitions, two biliary/pancreatic ducts) and eight parts in three rigid source compartments (liver segment, liver ligament association, tongue). Exact source seam graph is closed within this scope.',reviewBasis:'Original source names and the respiratory, vascular, duct, tongue and liver interface classes reviewed in gallery/anatomy-interface-review-r258.json; source-coordinate witnesses include the originally same-joint neighbouring partitions so the correction cannot open their existing seams.',field:'Piecewise linear blend between adjacent existing axial source-rig palettes. Source-cage anchor heights define parameterization. The field is constant at spine05 below the lowest axial anchor and at head above the highest anchor. This is a displayed kinematic correction, not tissue mechanics.',limits:['Source-to-exterior registration remains the R258 proxy cage.','No collision, sliding, strain constitutive law, organ pressure, vessel lumen or physiological volume constraint is introduced.','Source coincidence does not prove biological contact or watertightness. Unreviewed interfaces remain unmodified.','The continuous field can stretch or compress tissue; deformation diagnostics are required. Bones, cartilage components, solid organs, eyes and the male source remain rigid. Eight explicitly reviewed same-source compartment parts share one common rigid reference host; these host choices do not establish anatomical pivots or tissue behavior.'],datasets:{female:{parts,sourceSeams}}};
await fs.writeFile(output,'/* Exact source-reviewed continuity; generated by gallery/build_anatomy_continuity_map.mjs. */\nexport const ANATOMY_CONTINUITY_MAP='+JSON.stringify(map,null,2)+';\n');
console.log(JSON.stringify({output,sourceParts:selected.size,sourceSeamPairs:seams.size,sourceWitnessPoints:sourceSeams.reduce((n,s)=>n+s.matches.length,0),sha256:createHash('sha256').update(await fs.readFile(output)).digest('hex')},null,2));
