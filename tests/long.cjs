// Against an isolated archive server hosting one 120 second match.
const assert = require('node:assert/strict');
const {chromium} = require(process.env.MINDTRACE_PLAYWRIGHT || 'playwright-core');
const base = process.env.MINDTRACE_TEST_URL;
(async () => {
 const browser = await chromium.launch({channel:'msedge'});
 try {
  const page = await browser.newPage({viewport:{width:1034,height:889}});
  const results = [];
  const failures = [];
  page.on('pageerror',e=>failures.push(e.message));
  const matches = await (await page.request.get(base+'/api/matches')).json();
  const m = matches.find(x=>x.seconds===120);
  assert.ok(m);
  const tic=m.first_tic + (m.frames-2)*m.step;
  for (const seat of ['P1','P2','P3','P4','P1']) {
   const start = Date.now();
   if(!results.length) await page.goto(base+'/?match='+m.id+'&p='+seat+'&tic='+tic);
   else await page.locator('[data-player='+seat+']').click();
   await page.waitForFunction(([id,t])=>document.querySelector('.person b')?.textContent===id &&
    !document.querySelector('#workspace').inert && +document.querySelector('#tic').textContent.slice(4)===t,[seat,tic]);
   results.push({seat,ms:Date.now()-start});
  }
  await page.locator('[data-tab=history]').click();
  await page.locator('.entry').first().waitFor();
  await page.locator('#next').click();
  await page.locator('[data-tab=intent]').click();
  await page.getByText('末帧未提交').waitFor({state:'attached'});
  assert.deepEqual(failures,[]);
  console.log(JSON.stringify({id:m.id,tic,frames:m.frames,results,errors:failures},null,2));
 } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
