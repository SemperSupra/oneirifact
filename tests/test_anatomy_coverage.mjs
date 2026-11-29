import test from "node:test";
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {summarizeCoverage,filterCoverage} from "../site/anatomy/coverage-model.mjs";
const taxonomy=JSON.parse(await readFile(new URL("../site/human/anatomy-taxonomy.json",import.meta.url),"utf8"));
const audit=summarizeCoverage(taxonomy);
test("exact source census and no completeness inflation",()=>{
  assert.equal(audit.references.male.source_nodes,2234);
  assert.equal(audit.references.female.source_nodes,956);
  assert.equal(audit.references.female.adult_nodes,948);
  assert.equal(audit.references.female.excluded,8);
  assert.equal(audit.rows.length,15);
  assert.equal(audit.rows.reduce((v,r)=>v+r.male,0),2234);
  assert.equal(audit.rows.reduce((v,r)=>v+r.female,0),948);
  assert.equal(audit.references.male.status,"PARTIAL_SOURCE_REFERENCE");
  assert.equal(audit.references.female.status,"PARTIAL_SOURCE_REFERENCE");
});
test("source-qualified gap notes cannot be mistaken for source row counts",()=>{
  assert(audit.references.female.notes.some(n=>n.area==="external_reproductive"&&n.status==="NO_SEPARATELY_NAMED_COMPONENT_FOUND"));
  assert(audit.references.female.notes.some(n=>n.area==="muscular"&&n.detail.includes("Full limb/trunk muscle coverage is absent")));
  assert(audit.references.male.notes.some(n=>n.area==="mammary"));
  assert.equal(audit.rows.find(r=>r.system==="muscular").female,22);
  assert.equal(filterCoverage(audit.rows,{query:"lymphatic"}).length,1);
  assert.equal(filterCoverage(audit.rows,{query:"thyroid"}).length,1);
  const reproductive=audit.rows.find(r=>r.system==="reproductive");
  assert(reproductive.notes.some(n=>n.reference==="female"&&n.area==="external_reproductive"&&n.status==="NO_SEPARATELY_NAMED_COMPONENT_FOUND"));
  assert(reproductive.notes.some(n=>n.reference==="male"&&n.area==="mammary"));
  assert(filterCoverage(audit.rows,{gapsOnly:true}).length>=2);
});
test("unreviewed source drift fails closed",()=>{
  const copy=structuredClone(taxonomy);copy.datasets.female.adult_motion_source_nodes++;
  assert.throws(()=>summarizeCoverage(copy),/census mismatch/);
  const bad=structuredClone(taxonomy);bad.datasets.male.coverage_status="COMPLETE";
  assert.throws(()=>summarizeCoverage(bad),/Unreviewed/);
  const forged=structuredClone(taxonomy);forged.datasets.male.inventory_sha256="not pinned";
  assert.throws(()=>summarizeCoverage(forged),/identity/);
});
