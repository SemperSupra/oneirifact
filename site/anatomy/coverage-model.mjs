// Public exact-inventory audit only. Counts represent source rows, not individual anatomical completeness.
export const SCHEMA = "oneirifact.anatomy-taxonomy/v1";
export function summarizeCoverage(t) {
  if (!t || t.schema !== SCHEMA || !Array.isArray(t.systems) || !t.datasets) throw new Error("Unrecognized anatomy taxonomy");
  if (new Set(t.systems).size !== t.systems.length || t.systems.length !== 15) throw new Error("Invalid display systems");
  const references = {};
  for (const name of ["male","female"]) {
    const d = t.datasets[name], counts = d?.primary_category_counts;
    if (!d || !counts || !Array.isArray(d.excluded_from_adult_motion) || !Array.isArray(d.coverage_notes)) throw new Error(name+" inventory missing");
    if (!/^[a-f0-9]{64}$/.test(d.inventory_sha256)) throw new Error(name+" inventory identity missing");
    for (const val of Object.values(counts)) if (!Number.isSafeInteger(val) || val < 0) throw new Error("Invalid source count");
    const total = Object.values(counts).reduce((a,b)=>a+b,0);
    if (total !== d.source_nodes || d.adult_motion_source_nodes+d.excluded_from_adult_motion.length !== total) throw new Error(name+" source-row census mismatch");
    if (d.coverage_status !== "PARTIAL_SOURCE_REFERENCE") throw new Error("Unreviewed source coverage status");
    const notes = d.coverage_notes.map(n=>{
      if (!n || typeof n.area !== "string" || typeof n.status !== "string" || typeof n.detail !== "string") throw new Error("Malformed coverage note");
      return {reference:name,area:n.area,status:n.status,detail:n.detail,source_ids:Array.isArray(n.source_ids)?n.source_ids:[]};
    });
    references[name]={source_nodes:d.source_nodes,adult_nodes:d.adult_motion_source_nodes,excluded:d.excluded_from_adult_motion.length,sha256:d.inventory_sha256,counts,notes,status:d.coverage_status};
  }
  // Corpus gap areas are more specific than the fifteen display-system labels.
  // Map notes to their owning review filter without creating another geometry row.
  const noteSystem={external_reproductive:"reproductive",mammary:"reproductive",pregnancy:"reproductive",
    oral_dental:"digestive",soft_tissues:"connective"};
  const rows = t.systems.map(system=>({
    system, male:references.male.counts[system]??0, female:references.female.counts[system]??0,
    notes:[...references.male.notes,...references.female.notes].filter(n=>(noteSystem[n.area]??n.area)===system)
  }));
  return {revision:t.revision,scope:t.scope,systems:t.systems,references,rows,
    capabilities:t.capabilities||{},
    warnings:["A source row is not necessarily one complete bone, organ or muscle.",
      "The male and female reference inventories have different segmentation conventions.",
      "Adult organ references do not establish pediatric anatomy, continuous sex-characteristic morphology, tissue mechanics or physiological accuracy."]};
}
export function filterCoverage(rows,{query="",gapsOnly=false}={}) {
  const q=String(query).trim().toLocaleLowerCase();
  return rows.filter(r=>(!gapsOnly||r.notes.length>0||r.male===0||r.female===0)
    &&(!q||[r.system,...r.notes.map(n=>n.detail)].join(" ").toLocaleLowerCase().includes(q)));
}
