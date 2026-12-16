import {buildStageCoverage} from "./life-stage-gap.mjs";
import {summarizeCoverage,filterCoverage,parsePinnedTaxonomy} from "./coverage-model.mjs";
import {clearCoverageUi,setCoverageControlsEnabled} from "./coverage-ui.mjs";
const $=id=>document.getElementById(id);
let audit;
function text(id,value){$(id).textContent=String(value)}
function el(tag,txt,cls){const e=document.createElement(tag);if(txt!==undefined)e.textContent=String(txt);if(cls)e.className=cls;return e}
function renderRows(){
  const body=$("coverage-rows");body.replaceChildren();
  const view=document.querySelector('input[name="review"]:checked').value;
  const rows=filterCoverage(audit.rows,{query:$("search").value,view});
  for(const row of rows){
    const tr=el("tr");tr.append(el("th",row.system));tr.firstChild.scope="row";
    tr.append(el("td",row.male.toLocaleString()),el("td",row.female.toLocaleString()));
    const note=el("td",row.notes.length?row.notes.map(n=>n.reference+": "+n.status.replaceAll("_"," ").toLowerCase()).join(" · "):"No review note. Completeness unverified.");
    tr.append(note);body.append(tr);
  }
  text("row-count",rows.length+" of "+audit.rows.length+" systems shown");
}
function renderNotes(){
  const list=$("coverage-notes");list.replaceChildren();
  for(const reference of ["male","female"]) for(const n of audit.references[reference].notes){
    const item=el("li");item.append(el("strong",reference+" · "+n.area+" — "+n.status.replaceAll("_"," ").toLowerCase()),el("p",n.detail));
    list.append(item);
  }
}
function renderStageRows(stages){
  const list=$("stage-rows");list.replaceChildren();
  for(const stage of stages){
    const tr=el("tr");const name=el("th",stage.label);name.scope="row";tr.append(name);
    tr.append(el("td",stage.exterior_state==="PARAMETRIC_AUTHORING_ONLY"?stage.exterior_overlap[0]+"–"+stage.exterior_overlap[1]+" years (authoring only)":"Not source-supported"),
      el("td","0 qualified age-specific systems"),el("td",stage.adult_donor_reference==="PARTIAL_UNREGISTERED_ADULT_REFERENCE"?"Partial adult reference only":"Explicit adult comparison only"));
    list.append(tr);
  }
  text("stage-status",stages.length+" source-defined life stages; 0 qualified age-specific internal atlases.");
}
async function main(){
  clearCoverageUi();
  // Preflight the stage source before fetching or rendering taxonomy data, so
  // a late stage failure cannot leave a partially populated inventory.
  const stages=buildStageCoverage();
  const response=await fetch("../human/anatomy-taxonomy.json",{cache:"no-store"});
  if(!response.ok)throw Error("Taxonomy download failed: "+response.status);
  audit=summarizeCoverage(await parsePinnedTaxonomy(await response.arrayBuffer()));
  text("male-rows",audit.references.male.adult_nodes.toLocaleString());
  text("female-rows",audit.references.female.adult_nodes.toLocaleString());
  text("excluded",audit.references.female.excluded+" pregnancy-reference rows excluded from adult motion");
  text("revision",audit.revision);
  text("source-male",audit.references.male.sha256);
  text("source-female",audit.references.female.sha256);
  $("search").addEventListener("input",renderRows);
  for(const input of document.querySelectorAll('input[name="review"]')){
    text(input.value+"-count",filterCoverage(audit.rows,{view:input.value}).length);
    input.addEventListener("change",renderRows);
  }
  renderRows();renderNotes();renderStageRows(stages);
  setCoverageControlsEnabled(true);
  text("status",audit.rows.length+" systems await independent review. Inventory counts and notes cannot establish completeness.");
  $("status").dataset.loaded="true";
}
main().catch(e=>{clearCoverageUi();text("status","Unable to verify the anatomy inventory: "+e.message);$("status").dataset.loaded="error"});
