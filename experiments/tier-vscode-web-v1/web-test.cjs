const { chromium,firefox,webkit }=require('playwright');
const fs=require('node:fs/promises'),path=require('node:path'),assert=require('node:assert/strict');
const engine=process.env.BROWSER,out=process.env.EVIDENCE;
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 const browser=await ({chromium,firefox,webkit}[engine]).launch({headless:true});
 const page=await browser.newPage({viewport:{width:1280,height:800}});
 const events=[],checks=[];
 const check=(name,x)=>{assert.ok(x,name);checks.push(name);console.log('PASS',name);};
 page.on('console',m=>{if(events.length<300)events.push({type:m.type(),text:m.text().slice(0,1000)});});
 page.on('pageerror',e=>events.push({type:'pageerror',text:String(e)}));
 page.on('requestfailed',r=>events.push({type:'requestfailed',url:r.url(),error:r.failure()?.errorText}));
 const snap=async name=>page.screenshot({path:path.join(out,name+'.png'),timeout:10000});
 let frame;
 try{
  await page.goto('http://localhost:3000/',{waitUntil:'domcontentloaded',timeout:60000});
  await page.locator('.monaco-workbench').waitFor({timeout:90000});
  await snap('workbench');
  await page.keyboard.press('Control+p');
  await page.keyboard.type('demo.oi-fixture');
  await sleep(1000);await page.keyboard.press('Enter');
  const until=Date.now()+60000;
  while(Date.now()<until){for(const f of page.frames()){if(await f.locator('#status').count().catch(()=>0)){frame=f;break;}}if(frame)break;await sleep(300);}
  check('custom editor frame exists',frame);
  const status=frame.locator('#status');
  async function waitText(want){const end=Date.now()+20000;while(Date.now()<end){if(await status.textContent().catch(()=>null)===want)return;await sleep(100);}throw Error('Expected '+want+' observed '+await status.textContent());}
  await waitText('Ready');check('real WASM and document ready',await frame.locator('#source').textContent()==='{"revision":0,"x":20}');
  await snap('ready');
  await frame.locator('#select').click();await frame.locator('#x').fill('120');await frame.locator('#preview').click();
  await waitText('Preview only');check('preview does not change source',await frame.locator('#source').textContent()==='{"revision":0,"x":20}');
  check('visual preview position',await frame.locator('#object').getAttribute('x')==='120');await snap('preview');
  await frame.locator('#cancel').click();await waitText('Cancelled');check('cancel restores visual position',await frame.locator('#object').getAttribute('x')==='20');
  await frame.locator('#x').fill('120');await frame.locator('#preview').click();await waitText('Preview only');await frame.locator('#commit').click();await waitText('Committed');
  check('workspace commit acknowledged',await frame.locator('#source').textContent()==='{"revision":1,"x":120}');await snap('committed');
  await frame.locator('#save').click();await waitText('Saved');
  await frame.locator('#reopen').click();await waitText('Reopened');check('host document re-read exact bytes',await frame.locator('#source').textContent()==='{"revision":1,"x":120}');await snap('saved');
  await fs.writeFile(path.join(out,'result.json'),JSON.stringify({engine,browserVersion:browser.version(),checks,source:await frame.locator('#source').textContent(),scope:'actual local VS Code web host using extracted VSIX; synthetic 2D fixture; virtual workspace reread not cold process restart'},null,2));
 }catch(e){await snap('failure').catch(()=>{});await fs.writeFile(path.join(out,'failure.txt'),String(e.stack||e)+'\nframes: '+page.frames().map(f=>f.url()).join('\n'));throw e;}
 finally{await fs.writeFile(path.join(out,'events.json'),JSON.stringify(events,null,2));await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
