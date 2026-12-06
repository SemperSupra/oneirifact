const $=id=>document.getElementById(id); const vscode=acquireVsCodeApi();
let selected=false,base=0,pending=null,version=null,raw=null,loaded=false,inFlight=false;
const call=q=>JSON.parse(fixtureEdit(JSON.stringify(q)));
function display(r){$('source').textContent=r.raw;$('object').setAttribute('x',JSON.parse(r.raw).x);$('x').value=JSON.parse(r.raw).x;base=JSON.parse(r.raw).revision;}
function status(s){$('status').textContent=s;}
function select(){if(!loaded||inFlight)return;selected=true;$('object').classList.add('selected');status('Selected');}
$('object').onclick=select;$('select').onclick=select;
$('preview').onclick=()=>{if(!loaded||inFlight||!selected)return status('Select an object first');const r=call({op:'preview',expected:base,x:Number($('x').value)});if(r.error)return status(r.error);pending=r.preview.x;$('object').setAttribute('x',pending);status('Preview only');};
$('commit').onclick=()=>{if(!loaded||inFlight||pending===null)return;const r=call({op:'commit',expected:base,x:pending});if(r.error)return status(r.error);inFlight=true;vscode.postMessage({kind:'commit',baseRaw:raw,baseVersion:version,proposedRaw:r.raw});};
$('cancel').onclick=()=>{if(!loaded||inFlight)return;pending=null;display(call({op:'read'}));status('Cancelled');};
$('save').onclick=()=>{if(loaded&&!inFlight)vscode.postMessage({kind:'save'});};
$('reopen').onclick=()=>{if(loaded&&!inFlight)vscode.postMessage({kind:'reopen'});};
window.addEventListener('message',e=>{const m=e.data;if(m?.kind!=='document')return;const r=call({op:'open',raw:m.raw});inFlight=false;pending=null;if(r.error){loaded=false;$('source').textContent=m.raw;status('Read only: invalid snapshot');return;}loaded=true;raw=m.raw;version=m.version;display(r);status(m.status);});
(async()=>{const go=new Go();const response=await fetch(document.querySelector('meta[name=wasm-uri]').content);if(!response.ok)throw Error('WASM fetch '+response.status);const w=await WebAssembly.instantiate(await response.arrayBuffer(),go.importObject);go.run(w.instance);vscode.postMessage({kind:'ready'});})().catch(e=>status(String(e)));
