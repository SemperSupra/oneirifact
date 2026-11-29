import {summarizeCoverage,filterCoverage} from "./coverage-model.mjs";
const $=id=>document.getElementById(id);
let audit;
function text(id,value){$(id).textContent=String(value)}
function el(tag,txt,cls){const e=document.createElement(tag);if(txt!==undefined)e.textContent=String(txt);if(cls)e.className=cls;return e}
function renderRows(){
  const body=$("coverage-rows");body.replaceChildren();
  const rows=filterCoverage(audit.rows,{query:$("search").value,gapsOnly:$("gaps-only").checked});
  for(const row of rows){
    const tr=el("tr");tr.append(el("th",row.system));tr.firstChild.scope="row";
    tr.append(el("td",row.male.toLocaleString()),el("td",row.female.toLocaleString()));
    const note=el("td",row.notes.length?row.notes.map(n=>n.reference+": "+n.status.replaceAll("_"," ").toLowerCase()).join(" · "):"No named system-specific review note; completeness unknown");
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
async function main(){
  const response=await fetch("../human/anatomy-taxonomy.json",{cache:"no-store"});
  if(!response.ok)throw Error("Taxonomy download failed: "+response.status);
  audit=summarizeCoverage(await response.json());
  text("male-rows",audit.references.male.adult_nodes.toLocaleString());
  text("female-rows",audit.references.female.adult_nodes.toLocaleString());
  text("excluded",audit.references.female.excluded+" pregnancy-reference rows excluded from adult motion");
  text("revision",audit.revision);
  text("source-male",audit.references.male.sha256);
  text("source-female",audit.references.female.sha256);
  for(const id of ["search","gaps-only"])$(id).addEventListener("input",renderRows);
  renderRows();renderNotes();
  text("status","Inventory loaded; 15 display systems. Coverage remains incomplete.");
  $("status").dataset.loaded="true";
}
main().catch(e=>{text("status","Unable to verify the anatomy inventory: "+e.message);$("status").dataset.loaded="error"});
