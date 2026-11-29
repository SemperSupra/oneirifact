/* Read-only sampled surface evidence; never presented as continuous collision
 * detection or as a qualification of changed morphology, garments or organs. */
const $=id=>document.getElementById(id);
const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
const count=(sample,kind)=>sample.pairs.filter(p=>p.kind===kind).reduce((n,p)=>n+(p.counts.TRANSVERSE_INTERIOR_CROSSING||0),0);
export function createContactReviewUI({state,seekTo}){
  let catalogPromise,revision=0;const audits=new Map();
  function changed(){if(state.clip?.id?.startsWith('r260:')){revision++;$('surface-review').hidden=true;return;}const modified=state.renderer?.model.parametricReceipt||state.renderer?.model.poseOverrides?.size||state.clip?.animation_name?.startsWith('r260:');$('surface-current-scope').textContent=modified?'The displayed body or pose has changed. These observations describe the original source motion; the revised instance needs a new contact review.':'These observations describe the original body surfaces and supplied props. Clothing, anatomy overlays, depth, forces and between-sample contact remain unqualified.';}
  async function refresh(){
    const request=++revision,p=state.selected,clip=state.clip;$('surface-review').hidden=true;
    if(!p||!clip||clip.id?.startsWith('r260:'))return;
    try{
      catalogPromise||=fetch('contact-review.json').then(r=>{if(!r.ok)throw Error('Surface review index unavailable.');return r.json();});
      const catalog=await catalogPromise;let pack=catalog.packages.find(x=>x.id===p.id&&x.model_sha256===p.assets.model.sha256),record=pack?.clips.find(c=>c.animation===clip.animation_name),runtime=catalog.runtime;
      if(!record){const asset=p.assets.evidence?.find(x=>x.path.split('/').at(-1)==='surface-crossing.json');if(!asset)return;
        const key=p.id+':'+asset.sha256;if(!audits.has(key))audits.set(key,(async()=>{const response=await fetch(new URL(asset.path,p.baseURL));if(!response.ok)throw Error('Surface observations unavailable.');const bytes=await response.arrayBuffer(),hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('');if(bytes.byteLength!==asset.bytes||hash!==asset.sha256)throw Error('Surface observations do not match their source receipt.');return JSON.parse(new TextDecoder().decode(bytes));})());
        const audit=await audits.get(key);if(audit.model_sha256!==p.assets.model.sha256)throw Error('Surface observations describe a different model.');
        record={samples:audit.samples.filter(s=>s.clip===clip.animation_name).map(s=>({time_s:s.time_s,SELF:count(s,'SELF'),SELF_NEW_SINCE_REST:s.pairs.filter(p=>p.kind==='SELF').reduce((n,p)=>n+(p.source_rest_comparison?.absent_from_source_rest_crossing_pairs||0),0),INTER_PARTICIPANT:count(s,'INTER_PARTICIPANT'),BODY_OBJECT:count(s,'BODY_OBJECT')}))};
        pack={source_rest_self:audit.source_rest_self_baselines.map(b=>({actor:b.actors[0],pairs:b.counts.TRANSVERSE_INTERIOR_CROSSING||0}))};runtime='Blender 5.2.4 · exact producer evidence';
      }
      if(request!==revision||p!==state.selected||clip!==state.clip)return;
      $('surface-review').hidden=false;$('surface-summary').textContent=record.samples.length+' sampled times · '+runtime+'. Counts are crossing triangle pairs, not penetration depths or numbers of physical contacts. Source-rest self crossings: '+pack.source_rest_self.map(b=>'actor '+(b.actor+1)+' = '+b.pairs).join('; ')+'.';
      const body=$('surface-times');body.replaceChildren();
      for(const sample of record.samples){const row=el('tr'),time=el('td'),button=el('button',sample.time_s.toFixed(2)+' s');button.type='button';button.className='surface-seek';button.title='Inspect this recorded time in 3D';button.addEventListener('click',()=>seekTo(sample.time_s,p.id,clip.id));time.append(button);row.append(time);for(const kind of ['SELF','SELF_NEW_SINCE_REST','INTER_PARTICIPANT','BODY_OBJECT'])row.append(el('td',String(sample[kind])));body.append(row);}
      changed();
    }catch(error){if(request!==revision)return;$('surface-review').hidden=false;$('surface-summary').textContent=error.message;$('surface-times').replaceChildren();changed();}
  }
  for(const event of ['oneirifact-wardrobe-changed','oneirifact-detail-changed','oneirifact-human-design-changed','oneirifact-model-changed'])document.addEventListener(event,changed);
  document.addEventListener('oneirifact-clip-changed',refresh);
  return {refresh};
}
