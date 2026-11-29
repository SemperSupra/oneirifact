// Observe immediately after spawn: exit alone does not mean stdio has closed.
import {rm} from 'node:fs/promises';

export function observeBrowserClosure(browser){
  const state={browser,closed:null,spawnError:null};
  browser.once('error',error=>{state.spawnError=error;});
  state.promise=new Promise(resolve=>browser.once('close',(code,signal)=>{
    state.closed={code,signal};resolve(state.closed);
  }));
  return state;
}

async function waitForClose(state,timeoutMs){
  let timer;
  try{return await Promise.race([state.promise,new Promise(resolve=>{timer=setTimeout(()=>resolve(null),timeoutMs);})]);}
  finally{clearTimeout(timer);}
}

export async function closeBrowserProfile(state,profile,{graceMs=5000,killMs=5000}={}){
  const signals=[];
  if(state&&!state.closed){
    signals.push('SIGTERM');state.browser.kill('SIGTERM');
    if(!await waitForClose(state,graceMs)){
      signals.push('SIGKILL');state.browser.kill('SIGKILL');
      if(!await waitForClose(state,killMs))throw Error('Chromium did not close after bounded termination; its profile was retained.');
    }
  }
  // Removal is never attempted while the observed child remains open.
  await rm(profile,{recursive:true,force:true});
  return {status:'PASS_PROFILE_REMOVED_AFTER_PROCESS_CLOSE',browser_started:!!state,
    close:state?.closed||null,signals,profile_removed:true};
}

export function cleanupFailure(primary,errors){
  if(primary)return new AggregateError([primary,...errors],'Browser witness and cleanup failed',{cause:primary});
  return errors.length===1?errors[0]:new AggregateError(errors,'Browser cleanup failed');
}
