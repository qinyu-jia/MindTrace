const assert=require('node:assert/strict');
const playwright=process.env.MINDTRACE_PLAYWRIGHT || 'playwright-core';
const url=process.env.MINDTRACE_TEST_URL||'http://127.0.0.1:8765';
const {chromium}=require(playwright);
(async()=>{
 const b=await chromium.launch({channel:'msedge'});
 try {
  const p=await b.newPage({viewport:{width:1440,height:900}});
  const errors=[];
  p.on('pageerror',e=>errors.push(e));
  await p.goto(url);
  const first=await p.evaluate(()=>fetch('/api/matches').then(r=>r.json()).then(a=>a.find(m=>m.map==='map01')));
  assert.ok(first?.players?.length>=2,'需要一场真实 map01 档案作为回放验证样例');
  await p.goto(url+'/?match='+first.id);
  await p.waitForFunction(()=>document.getElementById('tic')?.textContent);
  const read=pn=>p.evaluate(path=>fetch(path).then(r=>r.json()),'/api/matches/'+first.id+'/'+pn);
  const frames=await read('P1');
  const index=[2,45,Math.floor(frames.length*.7)];
  const awaitTic=t=>p.waitForFunction(t=>document.getElementById('tic').textContent.endsWith(String(t).padStart(4,'0')),t);
  for(const i of index){
   await p.evaluate(i=>{
    const s=document.getElementById('scrub');
    s.value=i;
    s.dispatchEvent(new Event('input',{bubbles:true}));
   },i);
   await awaitTic(frames[i].tic);
   assert.deepEqual(await p.locator('.intent strong').allInnerTexts(),[frames[i].brain.goal,frames[i].brain.tactic]);
   const delta=await p.evaluate(async path=>{
    const canvas=document.querySelector('#footage'), copy=document.createElement('canvas');
    copy.width=canvas.width;copy.height=canvas.height;
    const image=new Image();image.src=path;await image.decode();copy.getContext('2d').drawImage(image,0,0);
    const a=canvas.getContext('2d').getImageData(0,0,copy.width,copy.height).data;
    const b=copy.getContext('2d').getImageData(0,0,copy.width,copy.height).data;
    let max=0;
    for(let i=0;i<a.length;i++)max=Math.max(max,Math.abs(a[i]-b[i]));
    return max;
   },'/api/matches/'+first.id+'/P1/'+i+'.jpg');
   assert.ok(delta<=1, 'canvas/JPEG 最大色差 '+delta);
  }
  console.log(first.id,'P1 三帧画面、决策与 tic 核对已过',index.map(i=>frames[i].tic));
  await p.locator('#tabs button[data-tab=memory]').click();
  if(await p.locator('.slot .link').count()) {
   await p.locator('.slot .link').first().click();
   await p.waitForFunction(()=>document.querySelector('#query')?.value!=='');
  }
  await p.locator('#roster [data-player=P2]').click();
  await p.waitForFunction(()=>document.querySelector('.person b').textContent==='P2');
  await awaitTic(frames[index.at(-1)].tic);
  await p.locator('#view [data-view=map]').click();
  assert.equal(await p.locator('#arena').isVisible(),true);
  await p.locator('#view [data-view=pov]').click();
  await p.waitForFunction(()=>document.querySelector('#footage').offsetWidth);
  await p.locator('#archive').click();
  await p.locator('#games button').first().waitFor();
  await p.locator('#close').click();
  for(const width of [330,390,768,1440]){
   await p.setViewportSize({width,height:840});
   assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),width);
  }
  assert.equal(errors.length,0);
  if (!process.argv.includes('--match')) return;
  await p.locator('.openSetup').click();
  await p.locator('#form').waitFor();
  await p.locator('[name=seconds]').fill('10');
  await p.locator('[name=seed]').fill('12345');
  await p.locator('[name=map]').selectOption('map02');
  await p.locator('.name').first().fill('试录');
  await p.locator('[name=courage]').first().fill('27');
  const start=p.waitForResponse(r=>r.url().endsWith('/api/run')&&r.request().method()==='POST');
  await p.locator('#launch').click();
  const response=await start;
  const body=await response.json();
  assert.equal(response.status(),202,JSON.stringify(body));
  await p.waitForFunction(id=>new URL(location.href).searchParams.get('match')===id&&document.getElementById('mapID').textContent==='MAP02',body.id,{timeout:75000});
  const newest=await p.evaluate(async id=>(await (await fetch('/api/matches')).json()).find(m=>m.id===id),body.id);
  assert.equal(newest.players[0].name,'试录');
  assert.equal(newest.players[0].traits.courage,.27);
  assert.equal(newest.seconds,10);
  assert.equal(errors.length,0);
  console.log('网页发起新对局并自动打开真实录像',newest.id);
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
