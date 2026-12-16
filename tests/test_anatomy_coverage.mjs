import test from "node:test";
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {summarizeCoverage,filterCoverage,parsePinnedTaxonomy} from "../site/anatomy/coverage-model.mjs";
import {clearCoverageUi} from "../site/anatomy/coverage-ui.mjs";
const taxonomyBytes=await readFile(new URL("../site/human/anatomy-taxonomy.json",import.meta.url));
const taxonomy=JSON.parse(taxonomyBytes.toString("utf8"));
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

test("every system remains open independently of notes and display counts",()=>{
  const rows=filterCoverage(audit.rows,{view:"open"});
  assert.equal(rows.length,15);
  assert(rows.every(row=>row.completeness==="UNVERIFIED"));
  const flagged=filterCoverage(rows,{view:"flagged"});
  const unflagged=filterCoverage(rows,{view:"unflagged"});
  assert.deepEqual(flagged,filterCoverage(rows,{gapsOnly:true}));
  assert.equal(flagged.length,8);
  assert.deepEqual(unflagged.map(r=>r.system).sort(),[
    "cardiac","neural","respiratory","sensory","skin","urinary","vascular"
  ]);
  assert.equal(new Set([...flagged,...unflagged]).size,rows.length);
  assert.equal(filterCoverage(rows,{view:"unflagged",query:" NEURAL "}).length,1);
  assert.equal(filterCoverage(rows,{view:"flagged",query:" NEURAL "}).length,0);
  assert.throws(()=>filterCoverage(rows,{view:"complete"}),/Invalid review/);
  const copy=structuredClone(taxonomy);
  copy.datasets.female.coverage_notes.push({area:"neural",status:"REVIEW",detail:"Additional review note"});
  copy.systems.reverse();
  const changed=summarizeCoverage(copy).rows;
  assert.equal(filterCoverage(changed,{view:"flagged"}).length,9);
  assert.equal(filterCoverage(changed,{view:"unflagged"}).length,6);
  assert.deepEqual(filterCoverage(changed,{view:"open"}).map(r=>r.system),copy.systems);
  assert(changed.every(row=>row.completeness==="UNVERIFIED"));
});

test("reject inventory drift even when the arithmetic total is preserved",()=>{
  const mutations=[
    [t=>{t.systems[1]="unrecognized"},/display systems/],
    [t=>{t.systems[1]=t.systems[0]},/display systems/],
    [t=>{const c=t.datasets.male.primary_category_counts;c.skeletal--;c.unrecognized=1},/unknown source category/],
    [t=>{const c=t.datasets.female.primary_category_counts;c.pregnancy_reference--;c.skeletal++},/census mismatch/],
    [t=>{const ids=t.datasets.female.excluded_from_adult_motion;ids[1]=ids[0]},/exclusion identity/],
    [t=>{t.datasets.female.excluded_from_adult_motion[0]="  "},/exclusion identity/],
    [t=>{t.datasets.female.excluded_from_adult_motion[0]=42},/exclusion identity/],
    [t=>{
      const d=t.datasets.male;
      d.primary_category_counts.vascular=Number.MAX_SAFE_INTEGER;
      d.source_nodes=d.adult_motion_source_nodes=Object.values(d.primary_category_counts).reduce((a,b)=>a+b,0);
    },/invalid source count/],
    [t=>{
      const d=t.datasets.female;
      for(const k of Object.keys(d.primary_category_counts)) d.primary_category_counts[k]=0;
      d.source_nodes=0;
      d.adult_motion_source_nodes=-d.excluded_from_adult_motion.length;
    },/invalid source count/]
  ];
  for (const [mutate,reason] of mutations){
    const t=structuredClone(taxonomy);
    mutate(t);
    assert.throws(()=>summarizeCoverage(t),reason);
  }
});

test("consumer admits only the exact pinned taxonomy bytes",async()=>{
  const exact=summarizeCoverage(await parsePinnedTaxonomy(taxonomyBytes));
  assert.equal(filterCoverage(exact.rows,{view:"open"}).length,15);
  assert.equal(filterCoverage(exact.rows,{view:"flagged"}).length,8);
  assert.equal(filterCoverage(exact.rows,{view:"unflagged"}).length,7);

  // Byte-preserving edits: same length and formatting, so identity is the
  // only thing that can catch the balanced substitution.
  const text=taxonomyBytes.toString("utf8");
  const balancedText=text.replace('"skeletal": 206','"skeletal": 205')
    .replace('"muscular": 431','"muscular": 432');
  assert.notEqual(balancedText,text);
  assert.equal(balancedText.length,text.length);
  assert.equal(summarizeCoverage(JSON.parse(balancedText)).references.male.source_nodes,2234);
  await assert.rejects(()=>parsePinnedTaxonomy(new TextEncoder().encode(balancedText)),/identity mismatch/);

  const whitespace=new Uint8Array(taxonomyBytes.length+1);
  whitespace.set(taxonomyBytes);whitespace[taxonomyBytes.length]=0x20;
  await assert.rejects(()=>parsePinnedTaxonomy(whitespace),/identity mismatch/);

  const malformedText=text.replace('"adult_motion_source_nodes": 948','"adult_motion_source_nodes": 949');
  assert.notEqual(malformedText,text);
  assert.equal(malformedText.length,text.length);
  await assert.rejects(()=>parsePinnedTaxonomy(new TextEncoder().encode(malformedText)),/identity mismatch/);
  assert.throws(()=>summarizeCoverage(JSON.parse(malformedText)),/census mismatch/);
});

test("failure state clears stale coverage UI and locks controls",()=>{
  const ids=["coverage-rows","coverage-notes","stage-rows","male-rows","female-rows",
    "open-count","flagged-count","unflagged-count","row-count","excluded","revision",
    "source-male","source-female","stage-status"];
  const elements=Object.fromEntries(ids.map(id=>[id,{
    children:["stale"],textContent:"stale",
    replaceChildren(){this.children=[]}
  }]));
  const controls=[{disabled:false},{disabled:false},{disabled:false},{disabled:false}];
  clearCoverageUi({
    getElementById:id=>elements[id],
    querySelectorAll:selector=>{
      assert.equal(selector,'#search, input[name="review"]');
      return controls;
    }
  });
  for(const id of ["coverage-rows","coverage-notes","stage-rows"])
    assert.deepEqual(elements[id].children,[]);
  for(const id of ["male-rows","female-rows","open-count","flagged-count","unflagged-count"])
    assert.equal(elements[id].textContent,"—");
  for(const id of ["row-count","excluded","revision","source-male","source-female"])
    assert.equal(elements[id].textContent,"");
  assert.equal(elements["stage-status"].textContent,"Age-source coverage unavailable.");
  assert(controls.every(control=>control.disabled));
});
