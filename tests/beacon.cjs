const {chromium}=require('playwright-core');
const assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
const path=require('node:path');
(async()=>{
 const browser=await chromium.launch({channel:'msedge'});
 try{
  const p=await browser.newPage();
  const errors=[];
  p.on('pageerror',e=>errors.push(e.message));
  for (const width of [1150,375]) {
   await p.setViewportSize({width,height:1000});
   await p.goto(pathToFileURL(path.resolve('experiments/v3-live/beacon/index.html')).href);
   assert.deepEqual(errors,[]);
   assert.equal(await p.locator('img').count(),5);
   assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),width);
   assert.ok(await p.evaluate(()=>[...document.images].every(img=>img.naturalWidth===400)));
   const btn=p.locator('nav button');
   assert.equal(await btn.count(),6);
   for (const i of [0,1,3,4,5,2]) {
    await btn.nth(i).click();
    assert.equal(await p.locator('#result').textContent(),[2,5].includes(i)?'继续探索':'去拿机枪');
   }
   if(width===1150)await p.screenshot({path:'experiments/v3-live/beacon/preview.png',fullPage:true});
   assert.deepEqual(errors,[]);
   console.log(width,'T489',await p.locator('#diff').textContent());
  }
 } finally {await browser.close()}
})().catch(e=>{console.error(e); process.exitCode=1});
