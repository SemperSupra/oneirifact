const vscode = require('vscode');
const decode = b => new TextDecoder().decode(b);
const canonical = raw => {
  if(typeof raw !== 'string' || raw.length > 100) return null;
  try { const x=JSON.parse(raw); if(!x || !Number.isSafeInteger(x.revision)||!Number.isSafeInteger(x.x)||x.revision<0||x.revision>1000000||x.x<0||x.x>180||JSON.stringify({revision:x.revision,x:x.x})!==raw) return null; return x; } catch {return null;}
};
function activate(context) {
 const root=context.extensionUri;
 const provider={async resolveCustomTextEditor(doc,panel){
  const w=panel.webview;
  const asset=name=>vscode.Uri.joinPath(root,'editor',name);
  w.options={enableScripts:true,localResourceRoots:[vscode.Uri.joinPath(root,'editor')]};
  const uri=name=>w.asWebviewUri(asset(name)).toString().replace(/&/g,'&amp;').replace(/"/g,'&quot;');
  const template=decode(await vscode.workspace.fs.readFile(asset('index.html')));
  let disposed=false,busy=false;
  const send=(status)=>{if(!disposed) return w.postMessage({kind:'document',raw:doc.getText(),version:doc.version,status});};
  const listener=vscode.workspace.onDidChangeTextDocument(e=>{if(e.document.uri.toString()===doc.uri.toString()) void send('Document changed');});
  const messages=w.onDidReceiveMessage(async m=>{
   if(!m||typeof m.kind!=='string')return;
   if(m.kind==='ready'||m.kind==='reopen'){await send(m.kind==='ready'?'Ready':'Reopened');return;}
   if(m.kind==='save'){if(busy)return;busy=true;try{await send(await doc.save()?'Saved':'Save refused');}finally{busy=false;}return;}
   if(m.kind!=='commit')return;
   if(busy){await send('Busy');return;}
   busy=true;
   try {
    const current=doc.getText(), before=canonical(current), after=canonical(m.proposedRaw);
    if(!vscode.workspace.isTrusted||vscode.workspace.fs.isWritableFileSystem(doc.uri.scheme)===false||!before||!after||m.baseVersion!==doc.version||m.baseRaw!==current||after.revision!==before.revision+1){await send('Stale or invalid commit refused');return;}
    const edit=new vscode.WorkspaceEdit();
    edit.replace(doc.uri,new vscode.Range(doc.positionAt(0),doc.positionAt(current.length)),m.proposedRaw);
    const ok=await vscode.workspace.applyEdit(edit);
    await send(ok&&doc.getText()===m.proposedRaw?'Committed':'Commit refused');
   }catch(e){await send('Commit failed');}finally{busy=false;}
  });
  panel.onDidDispose(()=>{disposed=true;listener.dispose();messages.dispose();});
  const csp="default-src 'none'; script-src "+w.cspSource+" 'wasm-unsafe-eval'; style-src "+w.cspSource+"; connect-src "+w.cspSource+";";
  w.html=template.replace('CSP_TOKEN',csp).replace('STYLE_URI',uri('style.css')).replace('WASM_URI',uri('editor.wasm')).replace('GO_URI',uri('wasm_exec.js')).replace('SCRIPT_URI',uri('host-editor.js'));
 }};
 context.subscriptions.push(vscode.window.registerCustomEditorProvider('oneirifact.fixture',provider,{supportsMultipleEditorsPerDocument:true}));
}
exports.activate=activate;
