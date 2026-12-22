const {chromium}=require(process.env.PLAYWRIGHT || process.env.TEMP+'/neo-web-test/node_modules/playwright-core');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({channel:'msedge'});
 try{
 const page=await browser.newPage({viewport:{width:1460,height:960}});
 const failures=[];
 page.on('pageerror',e=>failures.push(e.message));
 await page.goto('http://127.0.0.1:8765/');
 await page.waitForSelector('#roster [data-player=P1]');
 await page.waitForFunction(()=>new URL(location).searchParams.has('tic'));
 await page.locator('#roster [data-player=P2]').click();
 await page.waitForFunction(()=>new URL(location).searchParams.get('p')==='P2');
 await page.locator('#scrub').focus();
 await page.keyboard.press('End');
 await page.waitForFunction(()=>Number(new URL(location).searchParams.get('tic'))>300);
 await page.locator('#view [data-view=map]').click();
 await page.waitForFunction(()=>new URL(location).searchParams.get('view')==='map');
 await page.locator('#view [data-view=pov]').click();
 await page.locator('#scrub').focus();
 await page.keyboard.press('Home');
 await page.keyboard.press('Shift+ArrowRight');
 await page.waitForTimeout(350);
 await page.screenshot({path:'docs/ui-desktop.png'});
 await page.setViewportSize({width:390,height:844});
 await page.waitForTimeout(100);
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),390);
 await page.screenshot({path:'docs/ui-mobile.png'});
 assert.deepEqual(failures,[]);
 console.log(page.url());
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
