const {chromium}=require(process.env.MINDTRACE_PLAYWRIGHT||'playwright-core');
const assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
const url=process.argv[2]||pathToFileURL('publish/mindtrace/index.html').href;
(async()=>{
 const browser=await chromium.launch({channel:'msedge'});
 try{
 const page=await browser.newPage({viewport:{width:1366,height:840},reducedMotion:'reduce'});
 const errors=[];
 page.on('pageerror',e=>{console.log(e.message.slice(0,150));errors.push(e.message.slice(0,150))});
 page.on('response',r=>{if(r.status()>=400)errors.push(r.status()+' '+r.url().slice(0,120))});
 page.on('requestfailed',r=>console.log('request',r.url().slice(0,100),r.failure().errorText));
 page.setDefaultTimeout(8000);
 await page.goto(url);
 const snap=async name=>{if(process.env.MT_SNAP)await page.screenshot({path:process.env.MT_SNAP+'/'+name+'.png'})};
 await snap('intro');
 assert.match(await page.innerText('#winner'),/获取机枪/);
 await page.click('[data-t="489"]');
 await page.click('#undo');
 assert.match(await page.innerText('#winner'),/探索.*002627/);
 await page.locator('#trace').evaluate(e=>e.scrollIntoView());
 await snap('scene');
 await page.click('#undo');
 await page.click('#nodes button:last-child');
 await page.locator('#mind').evaluate(e=>e.scrollIntoView());
 await snap('mind');
 await page.click('#birth');
 assert.match(await page.innerText('#out'),/14.9877/);
 await page.click('#actual');assert.match(await page.innerText('#out'),/33.4702/);
 for(const btn of await page.locator('#groups button').all()){
  await btn.click();assert.equal(await page.locator('#plots polyline').count(),16);
 }
 await page.click('#groups button:first-child');
 assert.match(await page.innerText('#results'),/47.86/);
 await page.click('#zoom');
 await page.locator('#career').evaluate(e=>e.scrollIntoView());
 await snap('career');
 const f=page.frameLocator('#recording');
 await page.locator('#evidence').evaluate(e=>e.scrollIntoView());
 await f.locator('.episode.located').waitFor();
 await snap('desk');
 const read=async()=>f.locator('#tic').innerText();
 console.log(await read(),await f.locator('.episode.located').innerText().then(s=>s.slice(0,62)));
 assert.match(await read(),/489/);
 await f.locator('#next').click();
 await f.locator('#tic').filter({hasText:'491'}).waitFor();
 await f.locator('#prev').click();
 await f.locator('#tic').filter({hasText:'489'}).waitFor();
 await page.click('[data-at="1323"]');
 await f.locator('#tic').filter({hasText:'1323'}).waitFor();
 await f.locator('#play').click();await page.waitForTimeout(1000);await f.locator('#play').click();
 console.log('playing',await read());
 assert.doesNotMatch(await read(),/1323/);
 await f.locator('[data-player="P3"]').first().click();
 await f.locator('[data-player="P3"][aria-pressed="true"]').waitFor();
 await page.click('[data-at="489"]');await f.locator('.episode.located').waitFor();
 await page.click('#expand');await page.click('#close');
 await page.click('[data-t="429"]');
 await page.click('#openFrame');
 await f.locator('#tic').filter({hasText:'429'}).waitFor();
 await f.locator('[data-view="mind"]').click();
 await f.locator('#arena').waitFor();
 await f.locator('[data-view="pov"]').click();
 await f.locator('#footage').waitFor();
 if(url.includes('offline')){
  for(const id of ['notesDialog','storyDialog']){
   await page.click('footer [href="#'+id+'"]');await page.locator('#'+id+'[open]').waitFor();
   await page.click('#'+id+' button');
  }
 }
 for(const width of [1024,768,390,340]){
 await page.setViewportSize({width,height:820});
 await page.waitForTimeout(200);
 const overflow=await page.evaluate(()=>Array.from(document.querySelectorAll('section,header,nav')).filter(e=>e.scrollWidth>e.clientWidth+2&&e.id!=='mind').map(e=>e.id||e.tagName));
 console.log(width,overflow,await f.locator('body').evaluate(e=>[e.scrollWidth,e.clientWidth,e.scrollHeight,e.ownerDocument.defaultView.innerHeight]));
 if(width===390){await page.evaluate(()=>scrollTo(0,0));await snap('phone')}
 assert.deepEqual(overflow,[]);
 }
 assert.deepEqual(errors,[]);
 }finally{await browser.close()}
})().catch(e=>{console.error(e.message.slice(0,500));process.exitCode=1});
