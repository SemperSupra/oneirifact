/* Preserve actual source-frame failures. This produces evidence; it is not a
 * green collision gate and does not change the source clips or tolerance. */
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {MotionModel} from '../site/motion/motion-runtime.js';
import {auditModelContacts} from '../site/human/contact-audit.js';
import {readMotionFixture} from './motion_fixture.mjs';
const [directory,output]=process.argv.slice(2);if(!directory||!output)throw Error('Pass restored motion directory and evidence JSON path.');
const rows=[],specs=[
  ['r255-push-up-v2','push_up',[0,.25,.5,.75,1]],
  ['r255-wrestling-partner-takedown-v2','wrestling_partner_takedown',[0,.25,.5,.75,1]],
  ['r255-judo-partner-throw-v2','judo_partner_throw',[0,.25,.5,.75,1]],
  ['r246-male155flat','swimming_front_crawl',[0,.125,.25,.375,.5,.625,.75,.875,1]],
  ['r246-female185flat','swimming_front_crawl',[0,.25,.5,.75,1]],
  ['r255-cartwheel-v2','cartwheel',[0,.25,.5,.75,1]],
  ['r245-female185flat','standing',[0]],
];
for(const [packageId,animation,phases] of specs){
  const raw=await readMotionFixture(directory,packageId),hash=createHash('sha256').update(new Uint8Array(raw)).digest('hex'),model=new MotionModel(raw),clip=model.animations.find(a=>a.name===animation);if(!clip)throw Error('Missing expected clip '+animation);
  const times=[...new Set(phases.map(p=>p*clip.duration))];if(animation==='wrestling_partner_takedown')times.push(2.208333,2.25);
  for(const time of times.sort((a,b)=>a-b)){model.pose(animation,time);const begin=performance.now(),report=auditModelContacts(model,{max_witnesses:16,revision:hash,floor_y_m:animation.startsWith('swimming_')?null:0});rows.push({package_id:packageId,source_sha256:hash,duration_s:clip.duration,elapsed_ms:performance.now()-begin,...report});}
  console.error(packageId+': '+times.length+' sampled frames');
}
const evidence={schema:'oneirifact.motion-contact-baseline/v1',generated_utc:new Date().toISOString(),inspector_sha256:createHash('sha256').update(await fs.readFile(new URL('../site/human/contact-audit.js',import.meta.url))).digest('hex'),method:'EXACT_FULL_WEIGHT_CPU_EVALUATION_BVH_STRICT_TRIANGLE_CROSSINGS',tolerance_m:.0001,frames:rows.length,summary:rows.map(r=>({package_id:r.package_id,time_s:r.frame.time_s,status:r.status,...r.summary,complete:r.coverage.all_requested_pairs_tested,palms:r.actor_support.flatMap(a=>a.details.map(d=>({actor:a.actor,side:d.side,orientation:d.palm.orientation,dot_toward_ground:d.palm.dot_toward_ground})))})),reports:rows,limits:['Sparse frame sampling is not continuous-time collision clearance.','Crossing counts are triangle-pair witnesses, not distinct anatomical collision events or penetration depth.','Palmar-side source patches use handedness, not global-axis sign; their evaluated normals do not establish load-bearing contact or valid technique.','Original failed source products remain unchanged and unqualified.']};
await fs.mkdir(path.dirname(path.resolve(output)),{recursive:true});await fs.writeFile(output,JSON.stringify(evidence,null,2)+'\n');
console.log(JSON.stringify({path:path.resolve(output),frames:rows.length,observed_defect_frames:rows.filter(r=>r.status==='GEOMETRIC_DEFECT_OBSERVED').length,worst_self_crossings:Math.max(...rows.map(r=>r.summary.strict_self_crossings)),worst_between_crossings:Math.max(...rows.map(r=>r.summary.strict_between_crossings)),minimum_floor_clearance_m:Math.min(...rows.map(r=>r.summary.minimum_floor_clearance_m).filter(v=>v!==null)),all_frames_completed:rows.every(r=>r.coverage.all_requested_pairs_tested)},null,2));
