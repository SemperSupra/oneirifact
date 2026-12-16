// Public exact-inventory audit only. Counts represent source rows, not individual anatomical completeness.
export const SCHEMA = "oneirifact.anatomy-taxonomy/v1";
// Exact release taxonomy bytes. A taxonomy change must update this pin in the
// same reviewed change; declared donor hashes inside the JSON are not a
// substitute for verifying the bytes the consumer actually received.
export const TAXONOMY_SHA256 = "a9e0ee6eea54bc9db1990b045ec957aebd7a9585185659c56709d8eb1aff59ba";
export async function parsePinnedTaxonomy(bytes) {
  if (!globalThis.crypto?.subtle) throw new Error("Taxonomy identity verification unavailable");
  const digest = await globalThis.crypto.subtle.digest("SHA-256", bytes);
  const hex = [...new Uint8Array(digest)].map(b => b.toString(16).padStart(2, "0")).join("");
  if (hex !== TAXONOMY_SHA256) throw new Error("Anatomy taxonomy identity mismatch");
  return JSON.parse(new TextDecoder("utf-8", {fatal:true}).decode(bytes));
}
// The v1 display vocabulary matches tests/verify_anatomy_taxonomy.py. Order is presentational.
const systems = new Set(["skin","skeletal","muscular","connective","vascular","neural","lymphatic",
  "reproductive","respiratory","digestive","urinary","endocrine","sensory","cardiac","other"]);
const validCount = n => Number.isSafeInteger(n) && n >= 0;
export function summarizeCoverage(t) {
  if (!t || t.schema !== SCHEMA || !Array.isArray(t.systems) || !t.datasets) throw new Error("Unrecognized anatomy taxonomy");
  if (t.systems.length !== systems.size || new Set(t.systems).size !== systems.size ||
      t.systems.some(id => !systems.has(id))) throw new Error("Invalid display systems");
  const references = {};
  for (const name of ["male","female"]) {
    const d = t.datasets[name], counts = d?.primary_category_counts;
    if (!d || !counts || typeof counts !== "object" || Array.isArray(counts) ||
        !Array.isArray(d.excluded_from_adult_motion) || !Array.isArray(d.coverage_notes)) throw new Error(name+" inventory missing");
    if (typeof d.inventory_sha256 !== "string" || !/^[a-f0-9]{64}$/.test(d.inventory_sha256)) throw new Error(name+" inventory identity missing");
    const excluded = d.excluded_from_adult_motion;
    if (excluded.some(id => typeof id !== "string" || !id || id !== id.trim()) ||
        new Set(excluded).size !== excluded.length) throw new Error(name+" invalid exclusion identity");
    if (Object.keys(counts).some(id => !systems.has(id) && id !== "pregnancy_reference"))
      throw new Error(name+" unknown source category");
    if (![d.source_nodes,d.adult_motion_source_nodes,...Object.values(counts)].every(validCount))
      throw new Error(name+" invalid source count");
    const displayed = t.systems.reduce((sum,id) => sum + (counts[id] ?? 0), 0);
    if ((counts.pregnancy_reference ?? 0) !== excluded.length ||
        displayed !== d.adult_motion_source_nodes || displayed + excluded.length !== d.source_nodes)
      throw new Error(name+" source-row census mismatch");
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
    // Neither a note nor a nonzero inventory supplies independent qualification.
    completeness:"UNVERIFIED",
    notes:[...references.male.notes,...references.female.notes].filter(n=>(noteSystem[n.area]??n.area)===system)
  }));
  return {revision:t.revision,scope:t.scope,systems:t.systems,references,rows,
    capabilities:t.capabilities||{},
    warnings:["A source row is not necessarily one complete bone, organ or muscle.",
      "The male and female reference inventories have different segmentation conventions.",
      "Adult organ references do not establish pediatric anatomy, continuous sex-characteristic morphology, tissue mechanics or physiological accuracy."]};
}
// Preserve the original gapsOnly option as shorthand for the notes-or-empty view.
export function filterCoverage(rows,{query="",gapsOnly=false,view=gapsOnly?"flagged":"open"}={}) {
  if (!["open","flagged","unflagged"].includes(view)) throw new Error("Invalid review view");
  const q=String(query).trim().toLocaleLowerCase();
  return rows.filter(r=>{
    const flagged = r.notes.length > 0 || r.male === 0 || r.female === 0;
    if (view !== "open" && flagged !== (view === "flagged")) return false;
    return !q || [r.system,...r.notes.map(n=>n.detail)].join(" ").toLocaleLowerCase().includes(q);
  });
}
