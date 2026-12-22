// Run with MINDTRACE_TEST_URL pointing to the local replay desk. --career launches two real matches.
const assert=require('node:assert/strict');
const {chromium}=require(process.env.MINDTRACE_PLAYWRIGHT||'playwright-core');
const base=process.env.MINDTRACE_TEST_URL||'http://127.0.0.1:8765';
const a='20261220-011310-97d4a6',c='20261220-013841-04a3be',legacy='20261220-010434-1ea247';
(async()=>{
 const browser=await chromium.launch({channel:'msedge'});
 const p=await browser.newPage({viewport:{width:1440,height:920}});
 const errors=[];p.on('pageerror',e=>errors.push(e.message));p.setDefaultTimeout(8000);
 const loc=s=>p.locator(s), click=s=>loc(s).first().click();
 const selected=(tab,tic,person)=>p.waitForFunction(([t,n,id])=>{
   const q=new URL(location.href).searchParams;
   return !document.querySelector('#workspace').inert&&q.get('tab')===t&&q.get('tic')===String(n)&&q.get('p')===id&&+document.querySelector('#tic')?.textContent.slice(4)===n;
 },[tab,tic,person]);
 const start=async(id,who,t,tab='intent')=>{
  await p.goto(base+'/?match='+id+'&p='+who+'&tic='+t+'&tab='+tab);
  await loc('#tic').waitFor();await selected(tab,t,who);
 };
 const content=()=>loc('#readout').innerText();
 const metrics={};
 try{
  let then=Date.now();
  await start(a,'P2',175);
  metrics.load=Date.now()-then;
  assert.deepEqual((await loc('.option b').allTextContents()).slice(0,3),['23.8','20.5','11.4']);
  assert.match(await content(),/7 → 4/);
  await click('[data-option="2"]');assert.match(await loc('.terms').innerText(),/48\.7/);
  await click('.trail [data-tic="125"]');await selected('sense',125,'P2');
  await click('#backtrack');await selected('intent',175,'P2');
  assert.match(await loc('.terms').innerText(),/48\.7/);
  await click('.trail [data-tic="85"][data-panel="memory"]');await selected('memory',85,'P2');
  assert.match(await content(),/第 9 位/);
  await click('#backtrack');await selected('intent',175,'P2');
  await click('.trail [data-find^="Medikit@"]');await selected('history',175,'P2');
  const pair=await loc('.entry[data-jump="60"]').allTextContents();
  assert.ok(pair.some(s=>s.includes('遗忘'))&&pair.findIndex(s=>s.includes('遗忘'))<pair.findIndex(s=>s.includes('写入')));
  await click('.entry[data-jump="60"]');await selected('history',121,'P2');
  await click('#backtrack');await selected('intent',175,'P2');
  await click('[data-view=mind]');await click('#compare');
  assert.ok(await loc('#inset').isVisible());
  const safe=await p.evaluate(async()=>{
   const frames=await (await fetch('/api/matches/20261220-011310-97d4a6/P2')).json();
   const {knownObjects}=await import('/graphics.js'),{choices,evidenceIndex}=await import('/evidence.js');
   const index=evidenceIndex(frames), f=frames[87],a=choices(f,index),b=knownObjects(f);
   delete f.world;delete f.truth;
   return choices(f,index)===a&&JSON.stringify(b)===JSON.stringify(knownObjects(f));
  });assert.ok(safe);
  await click('[data-view=pov]');await click('[data-tab=memory]');
  await p.evaluate(()=>{const s=document.querySelector('#scrub');for(const i of [20,11,170,31,86]){s.value=i;s.dispatchEvent(new Event('input'))}});
  await selected('memory',173,'P2');
  assert.match(await loc('.slot').nth(6).innerText(),/Medikit@-320,-236/);
  await click('#prev');await selected('memory',171,'P2');
  await click('#prev');await selected('memory',169,'P2');
  then=Date.now();await click('[data-player=P1]');await selected('memory',169,'P1');
  metrics.swap=Date.now()-then;
  assert.match(await content(),/遗忘 \[Medikit@-320,-236\]/);
  await start(c,'P3',349);
  assert.match(await loc('.intent').innerText(),/P1/);
  await click('#next');await selected('intent',351,'P3');
  assert.match(await loc('.intent').innerText(),/P2/);
  await start(legacy,'P1',37);
  assert.match(await loc('.intent').innerText(),/检查/);
  assert.match(await loc('.intent').innerText(),/P4/);
  console.log('Archive provenance round trip, decision change, old replay, quick seek, PiP and isolated POV passed',metrics);
  const research=process.argv.includes('--v3-career');
  if(process.argv.includes('--career')||research){
   for(let i=1;i<=2;i++){
    await click(i===1?'.openSetup':'#rematch');
    await loc('[name=seconds]').fill('10');
    await loc('[name=map]').selectOption(i===1?'map01':'map02');
    if(i===1){
     await loc('#career').selectOption('new');
     if(research)await loc('#model').selectOption('v3-15');
     await loc('[name=career_name]').fill(research?'V3 · 工作台复核':'三人行 · 工作台复核')
    }else{
     if(research){
      assert.equal(await loc('#model').inputValue(),'v3-15');
      assert.ok(await loc('#model').isDisabled());
      assert.match(await loc('#modelNote').innerText(),/归因版本为 3/);
     }
     await click('#rotate')
    }
    const posted=p.waitForResponse(r=>r.url().endsWith('/api/run'));
    await click('#launch');
    const body=await (await posted).json();
    assert.ok(body.id,JSON.stringify(body));
    await p.waitForFunction(id=>new URL(location.href).searchParams.get('match')===id,body.id,{timeout:65000});
    await click('[data-tab=mind]');await loc('.drives').waitFor();
    assert.match(await loc('#subtitle').innerText(),new RegExp('第 '+i+' 场'));
    if(research)assert.equal(await loc('.growth button').count(),4);
    console.log('Career',i,body.id);
   }
  }
  const list=await p.evaluate(()=>fetch('/api/matches').then(r=>r.json()));
  const sequel=list.find(m=>m.previous&&list.some(g=>g.id===m.previous));
  if(sequel){
   const q=sequel.players[0],pre=list.find(m=>m.id===sequel.previous);
   const predecessor=pre.players.find(x=>x.uid===q.uid);
   if(predecessor){
    await start(sequel.id,q.id,sequel.first_tic,'mind');
    await click('#journal ~ .journal button[data-match="'+pre.id+'"]');
    await selected('mind',pre.first_tic+(pre.frames-1)*pre.step,predecessor.id);
    assert.equal(new URL(p.url()).searchParams.get('match'),pre.id);
    await click('#backtrack');await selected('mind',sequel.first_tic,q.id);
    assert.equal(new URL(p.url()).searchParams.get('match'),sequel.id);
    console.log('Cross-match return',sequel.id,q.id,pre.id,predecessor.id);
   }
  }
  const rematch='20261220-215732-789698', firstRound='20261220-215649-7a3003';
  if(list.some(m=>m.id===rematch)){
   then=Date.now();
   await start(rematch,'P4',197);
   const load=Date.now()-then;
   const pair=async()=> (await loc('.option b').allTextContents()).slice(0,2);
   assert.deepEqual(await pair(),['19.6','19.1']);
   if(process.argv.includes('--screens'))await p.screenshot({path:'docs/verification/reunion.png',fullPage:true});
   await click('.trail [data-tic="7"]');await selected('memory',7,'P2');
   assert.equal(new URL(p.url()).searchParams.get('match'),firstRound);
   assert.match(await loc('.slot.located').first().innerText(),/游隼 P3/);
   await click('#backtrack');await selected('intent',197,'P4');
   await click('.trail [data-tic="629"]');await selected('mind',629,'P1');
   assert.match(await loc('.journal.located').innerText(),/杀戮 \[P2\].*48.6%/);
   await click('#backtrack');await selected('intent',197,'P4');
   await click('[data-tab=mind]');await click('.lifeList summary');
   assert.match(await content(),/2 场往局/);
   await click('.lifeList button[data-match="'+firstRound+'"]');
   await selected('mind',523,'P2');
   await click('#backtrack');await selected('mind',197,'P4');
   assert.ok(await loc('.lifeList[open]').count());
   await click('[data-tab=intent]');
   then=Date.now();
   await click('[data-player=P1]');await selected('intent',197,'P1');
   const swap=Date.now()-then;
   assert.deepEqual(await pair(),['15.7','15.7']);
   assert.match(await content(),/同分/);assert.match(await content(),/本次切换武器/);
   console.log('Reunion T197 → T7, T629, T523, tie and switch passed',{load,swap});
   await start('20261220-215717-0798a5','P4',103);
   assert.deepEqual(await pair(),['32.3','32.0']);
   await click('[data-option="1"]');
   assert.match(await loc('.terms').innerText(),/改善/);
   await click('#archive');
   assert.match(await loc('[data-id="'+rematch+'"] .lineage').innerText(),/灯塔 退役.*新星3.*游隼/);
   await click('#close');
   for(const locator of ['match=unavailable','match='+rematch+'&p=P4&tic=198']){
    await p.goto(base+'/?'+locator);
    await loc('#begin').waitFor();
    assert.ok(await loc('#workspace').isHidden());
   }
  }
  const featured='20261220-214556-a2e5a9';
  if(list.some(m=>m.id===featured)){
   await start(featured,'P4',39);
   assert.match(await loc('.archiveFlag').innerText(),/第 2 场.*开局死亡/);
   assert.match(await content(),/1.0 分/);
   await click('.trail button[data-tic="987"]');
   await selected('mind',987,'P1');
   assert.match(await content(),/杀戮 \[P3\]/);
   await click('#backtrack');await selected('intent',39,'P4');
   await click('.trail button[data-tic="523"]');await selected('memory',523,'P2');
   assert.match(await content(),/P4/);
   await click('#backtrack');await selected('intent',39,'P4');
   assert.match(await content(),/瞄准偏差过大/);
   await click('[data-tab=memory]');assert.match(await content(),/余烬 往局记忆/);
   await click('[data-tab=intent]');
   console.log('P4 T39 → prior P1 T987 and P2 T523 → P4 T39');
  }
  const v2=list.find(m=>m.schema===2);
  if(v2){
   if(!list.some(m=>m.id===featured))await start(v2.id,'P1',v2.first_tic);
   for(const width of [1440,1034,970,768,390,330]){
    await p.setViewportSize({width,height:width===1034?889:900});
    for(const tab of ['mind','memory','sense','history','intent']){
     await click('[data-tab='+tab+']');
     const fit=await p.evaluate(()=>({
       width:document.documentElement.scrollWidth,
       clip:document.querySelector('#readout').scrollWidth-document.querySelector('#readout').clientWidth,
       bad:/undefined|NaN/.test(document.querySelector('#readout').innerText)}));
     assert.equal(fit.width,width);
     assert.ok(fit.clip<3,JSON.stringify({width,tab,fit}));
     assert.ok(!fit.bad,tab);
    }
    if(process.argv.includes('--screens')&&[1440,1034,390].includes(width)){
     await p.evaluate(()=>window.scrollTo(0,0));
     await p.screenshot({path:'docs/verification/desk-'+width+'.png',fullPage:true});
    }
    await click('.openSetup');await loc('#form').waitFor();
    assert.ok(await p.evaluate(()=>document.querySelector('#sheet').scrollWidth===document.querySelector('#sheet').clientWidth));
    await click('#close');
   }
  }
  assert.deepEqual(errors,[]);
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
