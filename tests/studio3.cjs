// Read-only Edge exercise. The launch POST is intercepted before it reaches the server.
const assert=require('node:assert/strict');
const {chromium}=require(process.env.MINDTRACE_PLAYWRIGHT||'playwright-core');
const base=process.env.MINDTRACE_TEST_URL||'http://127.0.0.1:8765';
const get=async path=>{
 const r=await fetch(base+'/api/'+path);
 assert.equal(r.status,200,path);
 return r.json();
};
const lastTic=m=>m.first_tic+(m.frames-1)*m.step;
const old='20261221-011028-95cf5e';
const echo='20261221-125337-d60101',first='20261221-125317-831cf4';

(async()=>{
 const list=await get('matches');
 const v3=list.filter(m=>m.model?.startsWith('v3'));
 const find=id=>list.find(m=>m.id===id);
 const match=process.env.MINDTRACE_V3?find(process.env.MINDTRACE_V3):find(echo)||v3.find(m=>m.video&&m.career)||v3[0];
 assert.ok(match&&v3.includes(match),'An archived V3 match is required');
 const seat=process.env.MINDTRACE_SEAT||'P1';
 const frames=await get('matches/'+match.id+'/'+seat);
 const all=frames.flatMap(f=>f.brain.episodes.map((e,j)=>({f,e,j})));
 const test=all.find(({e})=>e.after!==e.before&&e.refs.some(r=>r.label==='首次提交'&&
  frames.some(x=>x.tic===r.tic&&x.brain.options.length>=2))&&e.refs.some(r=>r.event!=null));
 assert.ok(test,'Select a match/player with at least one evaluated episode, submitted action and personal event');
 const {e,j,f}=test;
 const command=e.refs.find(r=>r.label==='首次提交');
 const event=e.refs.find(r=>r.event!=null);
 const browser=await chromium.launch({channel:'msedge'});
 const p=await browser.newPage({viewport:{width:1440,height:920}});
 p.setDefaultTimeout(10000);
 const errors=[],payloads=[],metrics={};
 p.on('pageerror',err=>errors.push(err.message));
 await p.route('**/api/run',route=>{
  payloads.push(route.request().postDataJSON());
  return route.fulfill({status:400,json:{error:'测试拦截'}});
 });
 const loc=s=>p.locator(s),click=s=>loc(s).first().click();
 const ready=async(m,id,tic,tab,anchor={})=>p.waitForFunction(expected=>{
  const q=new URL(location.href).searchParams;
  return !document.querySelector('#workspace').inert&&document.querySelector('#tic')&&
   +document.querySelector('#tic').textContent.slice(4)===+expected.tic&&
   Object.entries(expected).every(([k,v])=>q.get(k)===String(v));
 },{match:m,p:id,tic,tab,...anchor});
 const open=async(m,id,tic,tab,anchor={})=>{
  await p.goto(base+'/?'+new URLSearchParams({match:m,p:id,tic,tab,...anchor}));
  await ready(m,id,tic,tab,anchor);
 };
 const current=()=>ready(match.id,seat,f.tic,'mind',{episode:j});
 const card='.episode.located[data-episode="'+j+'"]';
 const back=async()=>{await click('#backtrack');await current();assert.equal(await loc(card).count(),1)};
 const fits=async()=>{
  const info=await p.evaluate(()=>{
   const panel=document.querySelector('#readout');
   return [document.documentElement.scrollWidth-innerWidth,panel.scrollWidth-panel.clientWidth,/undefined|NaN/.test(panel.innerText)];
  });
  assert.deepEqual(info,[0,0,false]);
 };
 try{
  let then=Date.now();
  await open(match.id,seat,lastTic(match),'mind');
  metrics.load=Date.now()-then;
  assert.match(await loc('#subtitle .model').innerText(),/V3/);
  assert.equal(await loc('.growth button').count(),4);
  assert.equal(await loc('.growth circle').count(),all.length);
  const point='.growth [data-sample="'+f.tic+'"][data-mark="'+j+'"]';
  then=Date.now();
  await click(point);await current();
  metrics.chart=Date.now()-then;
  assert.equal(await loc(card).count(),1);
  assert.match(await loc(card+' .outcome').innerText(),new RegExp(e.outcome));
  assert.ok((await loc(card+' .outcome').innerText()).includes((e.after*100).toFixed(3)));
  await p.reload();await current();
  await click(card+' summary');
  assert.ok((await loc(card+' details').innerText()).includes(String(e.raw)));
  assert.ok((await loc(card+' details').innerText()).includes(e.policy));
  for(const section of ['options','body']){
   then=Date.now();
   await click(card+' [data-tic="'+command.tic+'"][data-section="'+section+'"]');
   await ready(command.match,command.player,command.tic,'intent',{section});
   metrics[section]=Date.now()-then;
   assert.equal(await loc('.located[data-section="'+section+'"]').count(),1);
   if(section==='options'){
    assert.ok(await loc('.option.chosen.show').count());
    assert.ok(await loc('.option').count()>=2);
    await click('[data-option="1"]');assert.ok(await loc('.terms .termTable').count());
   }else assert.match(await loc('#readout').innerText(),/攻击指令/);
   await back();
   assert.ok(await loc(card+' details[open]').count());
  }
  then=Date.now();
  await click(card+' [data-tic="'+event.tic+'"][data-event="'+event.event+'"]');
  await ready(event.match,event.player,event.tic,'sense',{event:event.event});
  metrics.event=Date.now()-then;
  const raw=frames.find(x=>x.tic===event.tic).events[event.event];
  assert.ok((await loc('.located[data-event="'+event.event+'"]').innerText()).includes('T '+raw.tic));
  await back();
  await click('[data-filter="growth"][data-find=""]');
  await ready(match.id,seat,f.tic,'history',{filter:'growth'});
  assert.equal(await loc('#logRows [data-episode]').count(),Math.min(200,all.length));
  await click('#logRows [data-tic="'+f.tic+'"][data-episode="'+j+'"]');await current();
  for(const width of [1440,1034,768,390,330]){
   await p.setViewportSize({width,height:900});
   await fits();
  }
  await p.setViewportSize({width:1440,height:920});
  const uncertain=all.find(v=>v.e.R==null);
  if(uncertain){
   await open(match.id,seat,uncertain.f.tic,'mind',{episode:uncertain.j});
   assert.match(await loc('.episode.located .result').innerText(),/暂缓/);
   assert.match(await loc('.episode.located .measures').innerText(),/未知/);
   assert.ok(await loc('.episode.located .gaps').count());
  }
  const alternate=match.players.find(q=>q.id!==seat).id;
  await click('[data-player="'+alternate+'"]');
  await ready(match.id,alternate,uncertain?.f.tic??f.tic,'mind');
  assert.equal(new URL(p.url()).searchParams.get('episode'),null);
  assert.equal(await loc('.episode.located').count(),0);
  await click('.openSetup');
  assert.equal(await loc('#model').inputValue(),'v2');
  await loc('#model').selectOption('v3-0');
  await loc('#career').selectOption('new');
  await click('#launch');
  await loc('#hint').getByText('测试拦截').waitFor();
  assert.equal(payloads[0].model,'v3-0');
  assert.equal(Object.keys(payloads[0].players[0].traits).length,5);
  if(match.career&&await loc('#career [value="'+match.career+'"]').count()){
   await loc('#career').selectOption(match.career);
   assert.ok(await loc('#model').isDisabled());
   assert.equal(await loc('#model').inputValue(),match.model);
   await loc('#career').selectOption('');
   assert.equal(await loc('#model').inputValue(),'v3-0');
  }
  await click('#close');
  await click('#archive');await loc('#search').fill(match.model);
  assert.ok(await loc('#games [data-id="'+match.id+'"] .model').count());
  await click('#close');
  const sequel=[match,...v3].find(m=>m.previous&&find(m.previous));
  if(sequel){
   const player=sequel.players[0];
   await open(sequel.id,player.id,sequel.first_tic,'mind');
   const source=loc('.steps button[data-match][data-episode]').first();
   const d=await source.evaluate(el=>({...el.dataset}));
   assert.equal(find(d.match).players.find(q=>q.id===d.person).uid,player.uid);
   then=Date.now();await source.click();
   await ready(d.match,d.person,+d.tic,'mind',{episode:d.episode});
   metrics.cross=Date.now()-then;
   assert.equal(await loc('.episode.located').count(),1);
   await click('#backtrack');await ready(sequel.id,player.id,sequel.first_tic,'mind');
   console.log('Inherited',sequel.id,player.id,'to',d.match,d.person,d.tic,d.episode);
  }
  if(find(echo)&&find(first)){
   const here=()=>ready(echo,'P1',217,'mind',{episode:0});
   await open(echo,'P1',217,'mind',{episode:0});
   await click('.episode.located [data-tic="31"][data-phase="意图"]');
   await ready(first,'P2',31,'mind');
   assert.match(await loc('.journal.located').innerText(),/交战 \[P4\]/);
   await click('#backtrack');await here();
   await click('.episode.located [data-tic="103"][data-phase="意图"]');
   await ready(echo,'P1',103,'mind');
   assert.match(await loc('.journal.located').innerText(),/交战 \[P3\]/);
   await click('#backtrack');await here();
   await click('.episode.located button[data-episode="3"]');
   await ready(first,'P2',1423,'mind',{episode:3});
   assert.equal(await loc('.episode').count(),5);
   assert.match(await loc('.episode.located .result').innerText(),/交战/);
   await click('.episode.located summary');
   await click('.episode.located [data-tic="1271"][data-event="0"]');
   await ready(first,'P2',1271,'sense',{event:0});
   assert.match(await loc('.located').innerText(),/实际开火/);
   await click('#backtrack');await ready(first,'P2',1423,'mind',{episode:3});
   assert.equal(await loc('.episode details[open]').count(),1);
   await click('#backtrack');await here();
   console.log('Echo P1 T217 to P2 T31, P1 T103, P2 T1423 #3, P2 T1271 and back');
   await open(echo,'P1',495,'mind',{episode:0});
   for(const [slot,word] of [[0,'评价方向'],[3,'变化项'],[4,'首个对象']]){
    assert.ok((await loc('.episode[data-episode="'+slot+'"] .gaps').innerText()).includes(word));
   }
  }
  const zero='20261221-125337-7dfc5c';
  if(find(zero)){
   await open(zero,'P1',113,'mind',{episode:0});
   for(const tic of [111,113]){
    await click('.episode.located [data-section="status"][data-tic="'+tic+'"]');
    await ready(zero,'P1',tic,'sense',{section:'status'});
    assert.equal((await loc('.inventory').innerText()).includes('霰弹枪'),tic===113);
    await click('#backtrack');await ready(zero,'P1',113,'mind',{episode:0});
   }
  }
  if(find(old)){
   for(const [tic,index,source,tag] of [[11,0,11,'眼前'],[31,6,29,'记忆']]){
    await open(old,'P3',tic,'intent',{option:index});
    await loc('.terms button').filter({hasText:'补给 · '+tag}).first().click();
    await ready(old,'P3',source,'sense');
    assert.ok(await loc('.observed.located[data-object^="Shotgun@"]').count());
   }
   await open(old,'P3',175,'intent',{option:0});
   for(const label of ['交战意图形成','交战意图强化','交战欲望依据']){
    await loc('.terms .steps button').filter({hasText:label}).first().click();
    await loc('.journal.located').first().waitFor();
    await click('#backtrack');await ready(old,'P3',175,'intent',{option:0});
   }
   await click('[data-tab="mind"]');
   assert.match(await loc('#readout').innerText(),/未记录 V3/);
   assert.equal(await loc('.growth').count(),0);
  }
  assert.deepEqual(errors,[]);
  console.log('V3 desk passed',match.id,seat,'T',f.tic,'episode',j,'of',all.length,'timings ms',metrics);
 }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
