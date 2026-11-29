
/* R268 parallel diagnostic workcells: measure actual full-weight sourced clips.
 * Passing execution != contact, motion-technique, or anatomical realism acceptance.
 */
import {createHash} from "node:crypto";
import {readFile,writeFile,mkdir} from "node:fs/promises";
import {join,resolve} from "node:path";
import assert from "node:assert/strict";
import {MotionModel} from "../site/motion/motion-runtime.js";
import {auditModelContacts} from "../site/human/contact-audit.js";
import {readMotionFixture} from "./motion_fixture.mjs";
const cases={
  wrist:[
    ["r255-push-up-v2","push_up",[0,.125,.25,.375,.5,.625,.75,.875,1],0]
  ],
  partner:[
    ["r255-wrestling-partner-takedown-v2","wrestling_partner_takedown",[0,.125,.25,.375,.5,.625,.75,.875,1],0],
    ["r255-judo-partner-throw-v2","judo_partner_throw",[0,.25,.5,.75,1],0]
  ],
  aquatic:[
    ["r246-male155flat","swimming_front_crawl",[0,.125,.25,.375,.5,.625,.75,.875,1],null],
    ["r246-female185flat","swimming_front_crawl",[0,.25,.5,.75,1],null]
  ]
};
const [directory,output,cell]=process.argv.slice(2);
if(!directory||!output||!Object.hasOwn(cases,cell))throw Error("Usage: r268_contact_sweep.mjs restored_directory output_directory wrist|partner|aquatic");
await mkdir(output,{recursive:true});
const trials=[],counts={source_clips:0,sampled_poses:0,geometric_defect_poses:0,incomplete_poses:0};
const sourceInspectorSha=createHash("sha256").update(await readFile(new URL("../site/human/contact-audit.js",import.meta.url))).digest("hex");
for(const [packageId,clipName,phases,floor] of cases[cell]){
  const raw=await readMotionFixture(directory,packageId);
  const sourceSha=createHash("sha256").update(new Uint8Array(raw)).digest("hex");
  const model=new MotionModel(raw);
  const clip=model.animations.find(x=>x.name===clipName);
  assert(clip&&Number.isFinite(clip.duration)&&clip.duration>0,"Clip missing or invalid: "+clipName);
  counts.source_clips++;
  for(const phase of phases){
    const time=phase*clip.duration;
    model.pose(clipName,time);
    const t0=performance.now();
    const report=auditModelContacts(model,{max_witnesses:24,revision:sourceSha,floor_y_m:floor});
    const complete=report.coverage?.all_requested_pairs_tested===true;
    counts.sampled_poses++;
    if(report.status==="GEOMETRIC_DEFECT_OBSERVED")counts.geometric_defect_poses++;
    if(!complete)counts.incomplete_poses++;
    const self=report.summary?.strict_self_crossings??null,between=report.summary?.strict_between_crossings??null;
    if(!Number.isSafeInteger(self)||self<0||!Number.isSafeInteger(between)||between<0)throw Error("Invalid crossing evidence");
    trials.push({package_id:packageId,clip:clipName,source_sha256:sourceSha,phase,time_s:time,
      status:report.status,self_crossing_witnesses:self,between_actor_crossing_witnesses:between,
      min_floor_clearance_m:report.summary.minimum_floor_clearance_m,complete,elapsed_ms:performance.now()-t0,
      source_witnesses:report.witnesses??null});
  }
}
const summary={schema:"oneirifact.r268-contact-sweep/v1",cell,source_inspector_sha256:sourceInspectorSha,counts,trials,
  classification:"DIAGNOSTIC_ONLY_NOT_PHYSICAL_ACCEPTANCE",
  limitations:["A triangle crossing witness is not penetration depth or injury.",
    "Samples cannot establish continuous collision-free motion.",
    "No forces, friction, organ pressures, soft-tissue constitutive law or muscle dynamics are solved.",
    "No posed source mesh changes are committed, and failed original clips remain preserved."]};
await writeFile(join(output,"sweep-"+cell+".json"),JSON.stringify(summary,null,2)+"\n");
const safe=s=>String(s).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
const W=1120,H=110+trials.length*27;
const max=Math.max(1,...trials.map(r=>r.self_crossing_witnesses+r.between_actor_crossing_witnesses));
const lines=trials.map((r,i)=>{
  const y=80+i*27,width=(r.self_crossing_witnesses+r.between_actor_crossing_witnesses)/max*650;
  const short=r.package_id.replaceAll("r255-","").replaceAll("r246-","");
  return '<text x="16" y="'+(y+15)+'" font-size="12">'+safe(short+" @ "+r.phase.toFixed(3))+'</text>'+
    '<rect x="325" y="'+y+'" width="'+width.toFixed(1)+'" height="19" fill="#6c8990"/>'+
    '<text x="'+Math.min(1000,335+width).toFixed(1)+'" y="'+(y+14)+'" font-size="12">'+(r.self_crossing_witnesses+r.between_actor_crossing_witnesses)+'</text>';
}).join("\n");
const svg='<?xml version="1.0" encoding="UTF-8"?><svg xmlns="http://www.w3.org/2000/svg" width="'+W+'" height="'+H+'" viewBox="0 0 '+W+' '+H+'">'+
  '<rect width="100%" height="100%" fill="#f5f7f7"/><text x="16" y="31" font-size="21" font-family="sans-serif" fill="#163039">R268 '+safe(cell)+' — actual source crossing witnesses</text>'+
  '<text x="16" y="52" font-size="13" font-family="sans-serif" fill="#405358">Diagnostic sampled poses; not physical acceptance. Count of strict triangle-pair witnesses.</text>'+
  '<g font-family="sans-serif" fill="#203941">'+lines+'</g></svg>';
await writeFile(join(output,"sweep-"+cell+".svg"),svg);
console.log("R268_CONTACT_SWEEP_EXECUTED",JSON.stringify({cell,...counts,max_crossings:max,source_inspector_sha256:sourceInspectorSha}));
