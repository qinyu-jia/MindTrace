import {evidenceIndex} from './evidence.js';
import {nearestEpisode} from './growth.js';
import {$,esc,icon,time,maps,badge,date,hue,mapRenderer,knownObjects} from './graphics.js';
import {api,setup,archive,help,modelBadge} from './sessions.js';
import {indexEvents,timeline,hoverTimeline,lanes} from './events.js';
import {subject,renderInspector,detailKey} from './inspector.js';

for(const el of document.querySelectorAll('[data-icon]'))el.outerHTML=icon(el.dataset.icon);
const ui={frames:[],index:0,playing:false,mode:'pov',tab:'intent',filter:'',query:'',detail:0};
const embedded=window.mindtraceReplay;
const params=new URLSearchParams(embedded?.initial ?? location.search);
let job=null,timer=null,active=0,drawn=0;
const cache=new Map(),past=[];
const anchors=['episode','event','section'];
let catalog=[];
// Rendering is committed only after the requested frame has decoded.
function clearOverlays(){
 $('readout').replaceChildren();$('hud').replaceChildren();
 $('tic').textContent='…';$('inset').hidden=true;
}
const canvas=$('footage'),ctx=canvas.getContext('2d');

function toast(msg){
 clearTimeout(timer);$('message').textContent=msg;$('message').hidden=false;
 timer=setTimeout(()=>$('message').hidden=true,6000);
}
function wait(text){
 $('loading').textContent=text;
 $('loading').hidden=!text;
}
function failure(e){
 pause();wait('');toast(e.message);
 if(!ui.frames.length)empty('未能打开档案。'+e.message);
}
function empty(title){
 $('workspace').hidden=true;
 $('splash').hidden=false;
 $('splash').innerHTML='<img src="/mark.svg" width="56" alt=""><h1>第一场比赛，从这里开始</h1><p>'+esc(title)+'</p><button class="cta" id="begin">'+icon('plus')+'新建对局</button>';
 $('begin').onclick=showSetup;
}
function href() {
 if(!ui.match||!ui.frames.length)return;
 const p=new URLSearchParams({match:ui.match.id,p:ui.player.id,tic:ui.frames[ui.index].tic,tab:ui.tab});
 if(ui.mode!=='pov')p.set('view',ui.mode);
 if(ui.compare)p.set('compare','1');
 if(ui.tab==='intent'&&ui.detail!=null)p.set('option',ui.detail);
 for(const key of anchors)if(ui.target?.[key]!=null)p.set(key,ui.target[key]);
 if(ui.tab==='history'){if(ui.query)p.set('q',ui.query);if(ui.filter)p.set('filter',ui.filter)}
 if(embedded)embedded.position(p);
 else history.replaceState(null,'','?'+p);
}
function setView(mode,match=ui.match) {
 const recorded=match?.video!==false;
 const pov=$('view').querySelector('[data-view="pov"]');
 pov.disabled=!recorded;
 pov.title=recorded?'第一视角':'本场仅保存轨迹，可切换认知地图与观战地图';
 if(!recorded && mode==='pov')mode='mind';
 ui.mode=mode;
 if(mode!=='map'&&ui.filter==='truth')ui.filter='';
 $('arena').hidden=mode==='pov';canvas.hidden=mode!=='pov';
 if(mode==='pov'&&ui.frames.length)ctx.clearRect(0,0,canvas.width,canvas.height);
 for(const b of $('view').children)b.setAttribute('aria-pressed',b.dataset.view===mode);
}
function setTab(name,fresh=true){
 ui.target=null;
 ui.tab=name;
 for(const b of $('tabs').children)b.setAttribute('aria-pressed',b.dataset.tab===name);
 if(fresh){renderInspector(ui,true);href()}
}
function roster(){
 $('roster').innerHTML=ui.match.players.map(p=>'<button title="'+esc(p.name)+'" aria-pressed="'+(p.id===ui.player.id)+'" data-player="'+p.id+'">'+badge(p.id)+'<span>'+esc(p.name)+'</span></button>').join('');
 $('subject').innerHTML=subject(ui.player);
 $('inspector').style.setProperty('--hue',hue(ui.player.id));
}
function queue(i) {
 if(cache.has(i))return cache.get(i);
 const image=new Image();
 const promise=new Promise((resolve,reject)=>{
  image.onload=()=>resolve(image);
  image.onerror=()=>reject(Error('第 '+(i+1)+' 帧画面不可用'));
  if(embedded)embedded.image(ui.player.id,i).then(src=>image.src=src,reject);
  else image.src='/api/matches/'+encodeURIComponent(ui.match.id)+'/'+ui.player.id+'/'+i+'.jpg';
 });
 cache.set(i,promise);
 return promise;
}
async function showFrame(value,fresh=false){
 if(!ui.frames.length)return;
 const id=++drawn;
 const i=Math.max(0,Math.min(ui.frames.length-1,value));
 if(ui.mode==='pov'){
  const delay=setTimeout(()=>{if(id===drawn)wait('正在读取画面…')},180);
  try{
   const img=embedded?.frame?await embedded.frame(ui.player.id,i):await queue(i);
   if(id!==drawn)return;
   ctx.drawImage(img,0,0,canvas.width,canvas.height);
   if(ui.playing&&!embedded?.frame)for(let n=i+1;n<Math.min(i+6,ui.frames.length);n++)queue(n).catch(()=>cache.delete(n));
   if(cache.size>48)for(const key of cache.keys())if(Math.abs(key-i)>20)cache.delete(key);
  } catch(e){
   if(id!==drawn)return;
   wait('');
   cache.delete(i);
   ctx.clearRect(0,0,canvas.width,canvas.height);
   toast(e.message);pause();
  }finally{clearTimeout(delay)}
 }
 if(id!==drawn)return;
 wait('');
 if(i!==ui.index){ui.detail=null;ui.target=null}
 drawMaps(i);
 ui.index=i;
 $('scrub').value=i;
 $('scrub').setAttribute('aria-valuetext',time(ui.frames[i].tic));
 const ratio=i/(ui.frames.length-1||1);
 $('timeline').style.setProperty('--progress',(ratio*100)+'%');
 $('clock').innerHTML=time(ui.frames[i].tic)+'<span> / '+time(ui.frames.at(-1).tic)+'</span>';
 $('prev').disabled=i===0;$('next').disabled=i===ui.frames.length-1;
 renderInspector(ui,fresh);
 if(ui.target)spotlight(ui.target,false);
 if(!ui.playing)href();
}

function drawMaps(i) {
 const f=ui.frames[i]; if(!f)return;
 const trail=ui.frames.slice(Math.max(0,i-24),i).map(s=>s.self);
 $('inset').hidden=!ui.compare;
 $('compare').setAttribute('aria-pressed',!!ui.compare);
 $('compare').querySelector('span').textContent=ui.compare?'收起':ui.mode==='map'?'认知小窗':'观战小窗';
 if(ui.mode!=='pov')ui.draw(ui.mode==='map'?f.world:knownObjects(f),ui.player,trail,ui.mode==='mind');
 if(ui.compare)ui.pip(ui.mode==='map'?knownObjects(f):f.world,ui.player,trail,ui.mode==='map');
}
function thread(){
 const logo=document.querySelector('.brand img').getBoundingClientRect(),line=$('timeline').getBoundingClientRect(),
   w=$('thread').getBoundingClientRect(),x=logo.right-logo.width*.034-w.x,
   y=logo.top+logo.height*.536-w.y,y2=line.top+line.height/2-w.y,left=line.left-w.x;
 $('thread').querySelector('path').setAttribute('d','M'+x+' '+y+' C'+(x+28)+' '+(y-12)+' '+(x+28)+' '+(y+12)+' '+x+' '+(y+16)+
 ' C'+(x-80)+' '+(y+41)+' '+(left-41)+' '+(y+5)+' '+(left-41)+' '+(y+74)+
 ' V'+(y2-60)+' Q'+(left-41)+' '+y2+' '+left+' '+y2);
}
function playing(is){
 ui.playing=is;
 $('play').innerHTML=icon(is?'pause':'play');
 $('play').title=is?'暂停 (空格)':'播放 (空格)';
 $('play').setAttribute('aria-label',is?'暂停':'播放');
}
let playToken=0;
function pause(){
 ++playToken;
 if(ui.playing){
  ++drawn;wait('');
  playing(false);
  if(ui.tab==='history')renderInspector(ui,true);
  href();
 }
}
function play(){
 if(!ui.frames.length||$('workspace').inert)return;
 if(ui.playing){pause();return}
 const token=++playToken;
 playing(true);
 let t=performance.now();
 const base=ui.index===ui.frames.length-1?0:ui.index;
 const tick=async()=>{
  if(!ui.playing||playToken!==token)return;
  const delta=Math.floor((performance.now()-t)*ui.match.fps*Number($('rate').value)/1000);
  const i=Math.min(ui.frames.length-1,base+delta);
  if(i!==ui.index){
   const start=performance.now();
   await showFrame(i);
   // A network stall must not fast-forward through the missing decisions.
   const elapsed=performance.now()-start;
   if(embedded && elapsed>100)t+=elapsed;
  }
  if(playToken!==token)return;
  if(i===ui.frames.length-1){pause();return}
  requestAnimationFrame(tick);
 };
 requestAnimationFrame(tick);
}
function seek(i){
 pause();showFrame(i);
}
function nearest(frames,tic){
 let best=0;
 for(const [i,f] of frames.entries())if(Math.abs(f.tic-tic)<Math.abs(frames[best].tic-tic))best=i;
 return best;
}
async function load(m,person,tic,first=false,restore=null){
 const n=++active;
 pause();++drawn;
 const same=ui.match?.id===m.id;
 const player=m.players.find(p=>p.id===person)||m.players[0];

 $('workspace').inert=true;
 wait('同步 '+player.name+' 的思维轨迹…');
 try {
  const path='matches/'+encodeURIComponent(m.id)+'/';
  const [frames,arena]=await Promise.all([api(path+player.id),same?ui.arena:api(path+'arena')]);
  if(n!==active)return;
  if(!frames.length||!frames[0].brain)throw Error('该场次没有决策记录');
  if(restore&&tic!=null&&!frames.some(f=>f.tic===tic&&(!restore.life||f.self.life===restore.life)))throw Error('档案缺少精确的来源帧，未跳转。');
  if(!same&&!restore)past.length=0;
  if(first)restore={tab:params.get('tab'),mode:params.get('view'),query:params.get('q'),filter:params.get('filter'),compare:params.get('compare')==='1',detail:params.has('option')?+params.get('option'):null};
  if(first)restore.target=Object.fromEntries(anchors.filter(k=>params.has(k)).map(k=>[k,params.get(k)]));
  if(!same||restore){
   ui.query=restore?.query||'';ui.filter=restore?.filter||'';
   setTab(['mind','memory','history','intent','sense'].includes(restore?.tab)?restore.tab:'intent',false);
   ui.compare=!!restore?.compare;
   setView(['mind','map'].includes(restore?.mode)?restore.mode:'pov',m);
  }
  ui.match=m;ui.frames=frames;ui.arena=arena;ui.player=player;ui.detail=null;cache.clear();
  ui.prior=m.career?catalog.filter(g=>g.career===m.career&&g.round<m.round):[];
  ui.rows=indexEvents(frames);ui.evidence=evidenceIndex(frames,m.players,ui.prior);
  ui.draw=mapRenderer($('arena'),arena);
  ui.pip=mapRenderer($('inset'),arena);
  canvas.width=m.width;canvas.height=m.height;
  $('workspace').hidden=false;$('splash').hidden=true;
  $('scrub').max=frames.length-1;$('scrub').disabled=false;
  $('mapID').textContent=m.map.toUpperCase();
  $('mapName').textContent=maps[m.map]||m.map;
  $('subtitle').innerHTML='<span>'+m.players.length+' 人个人赛</span><span>'+m.seconds+' 秒</span><span>种子 '+esc(m.seed)+'</span><time>'+date(m.created)+'</time>';
  if(m.model?.startsWith('v3'))$('subtitle').insertAdjacentHTML('beforeend',modelBadge(m));
  if(m.career)$('subtitle').insertAdjacentHTML('beforeend','<span>'+esc(m.career_name)+' · 第 '+Number(m.round)+' 场</span>');
  const flagged=[m,...ui.prior].filter(g=>g.initial_deaths?.length||g.anomalies?.length);
  if(flagged.length){
   const title=flagged.map(g=>(g.round?'第 '+g.round+' 场 · ':'')+
    (g.initial_deaths?.length?g.initial_deaths.join('、')+' 开局死亡':g.anomalies.join('、'))).join(' / ');
   $('subtitle').insertAdjacentHTML('beforeend','<span class="archiveFlag" title="'+esc(title)+'">⚠ '+esc(title)+'</span>');
  }
  $('rematch').lastChild.textContent=m.career?'继续生涯':'沿用配置';
  $('signal').innerHTML=Object.entries(lanes).slice(0,3).map(([k,[label,color]])=>
   '<button data-lane="'+k+'" title="筛选'+label+'"><i style="background:'+color+'"></i>'+label+'</button>').join('');
  $('source').textContent=m.engine+'　/　'+(m.video?m.width+' × '+m.height:'仅轨迹 · 未录第一视角')+'　/　'+m.fps+' fps';
  roster();clearOverlays();trailButton();thread();
  timeline(frames,ui.rows);
  const start=tic!=null?nearest(frames,tic):
   Math.max(0,frames.findIndex(f=>f.tic>=32&&!f.self.dead&&f.visible.some(v=>v.kind==='enemy')));
  if(!same)$('rate').value='1';
  ui.index=start;
  ui.target=restore?.target;
  if(Number.isInteger(restore?.detail)&&frames[start].brain.options[restore.detail])ui.detail=restore.detail;
  await showFrame(start,true);
  if(n===active)restorePanel(restore);
 } catch(e){if(n===active)failure(e)}
 finally{if(n===active)$('workspace').inert=false}
}
function trailButton(){
 const btn=$('backtrack'),v=past.at(-1);
 btn.hidden=!v;
 if(v){
  const round=v.match.id!==ui.match.id&&v.match.round?'第 '+v.match.round+' 场 · ':'';
  btn.innerHTML=icon('rewind')+'返回 '+round+esc(v.person)+' · TIC '+v.tic;
 }
}
// A reference names its object in the referring frame's seats. Resolve the
// historical seat from the stable identity only for navigation in the archive.
function evidenceTarget(d,m){
 for(const key of anchors)if(d[key]!=null)return {[key]:d[key]};
 let object=d.object;
 if(m.id!==ui.match.id&&object&&/^(P[1-5]|@.+)$/.test(object)){
  const uid=object[0]==='@'?object.slice(1):ui.match.players.find(p=>p.id===object)?.uid;
  object=uid&&m.players.find(p=>p.uid===uid)?.id;
  if(!object)return null;
 }
 return {object,kind:d.kind,phase:d.phase};
}
function spotlight(target,scroll=true){
 const pane=$('readout');
 for(const row of pane.querySelectorAll('.located'))row.classList.remove('located');
 if(!target||!Object.values(target).some(Boolean))return false;
 const selection=target.episode!=null?'.episode':target.event!=null?'div[data-event]':target.section?'[data-section]:not(button)':'.journal,.att,.slot,.observed';
 const rows=[...pane.querySelectorAll(selection)].filter(row=>
  Object.entries(target).every(([k,v])=>!v||row.dataset[k]===v));
 if(!rows.length&&target.phase==='欲望'){
  const initial=pane.querySelector('.journal[data-phase="欲望"]:not([data-kind])');
  if(initial)rows.push(initial);
 }
 if(!rows.length)return false;
 for(const row of rows)row.classList.add('located');
 if(scroll)rows[0].scrollIntoView({block:target.episode!=null?'start':'center'});
 return true;
}
function restorePanel(v){
 if(!v)return;
 const pane=$('readout');
 if(v.expanded)for(const item of pane.querySelectorAll('details')){
  item.open=v.expanded.includes(detailKey(item));
 }
 if(v.top!=null)pane.scrollTop=v.top;
 else if(!spotlight(v.target)){
  if(anchors.some(k=>v.target?.[k]!=null))toast('该帧缺少指定记录，未推断来源。');
  else if(v.tab==='mind'&&!ui.frames[ui.index].brain.episodes)$('journal')?.scrollIntoView({block:'center'});
 }
}
function saveVisit(){
 const {match,player,index,frames,tab,mode,filter,query,detail,compare}=ui;
 const expanded=Array.from($('readout').querySelectorAll('details[open]'),detailKey);
 past.push({match,person:player.id,tic:frames[index].tic,tab,mode,filter,query,detail,compare,expanded,target:ui.target,top:$('readout').scrollTop});
 if(past.length>40)past.shift();
 trailButton();
}
async function go(v){
 if(v.match.id!==ui.match.id||v.person!==ui.player.id){
  await load(v.match,v.person,v.tic,false,v);
  return;
 }
 const i=nearest(ui.frames,v.tic);
 if(ui.frames[i].tic!==v.tic||(v.life&&v.life!==ui.frames[i].self.life))throw Error('找不到对应生命段中的证据。');
 ui.query=v.query;ui.filter=v.filter;ui.compare=v.compare;
 setTab(v.tab,false);setView(v.mode);
 ui.index=i;ui.detail=v.detail;ui.target=v.target;
 const n=++active;
 $('workspace').inert=true;
 try{
  await showFrame(i,true);
  if(n===active)restorePanel(v);
 }finally{if(n===active)$('workspace').inert=false}
}
async function follow(d){
 pause();
 const n=active;
 const cross=d.match&&d.match!==ui.match.id;
 if(cross&&!catalog.some(m=>m.id===d.match))catalog=await api('matches');
 const m=cross?catalog.find(g=>g.id===d.match):ui.match;
 const identity=d.uid||(cross?ui.player.uid:null);
 if(n!==active)return;
 if(!m||d.person&&!m.players.some(p=>p.id===d.person&&(!identity||identity===p.uid)))return toast('原始档案不可用，证据止于此处。');
 saveVisit();
 await go({match:m,target:evidenceTarget(d,m),person:d.person||ui.player.id,tic:d.tic!=null?+d.tic:ui.frames[ui.index].tic,
  mode:ui.mode==='map'&&(d.section||d.event!=null||d.episode!=null)?'mind':ui.mode,compare:ui.compare,life:+d.life,
  query:d.find||'',filter:d.filter||'',tab:d.panel||'history',detail:d.section==='options'?0:null});
}
$('backtrack').onclick=()=>{pause();const v=past.pop();trailButton();if(v)go(v).catch(failure)};
$('compare').onclick=e=>{e.stopPropagation();ui.compare=!ui.compare;drawMaps(ui.index);href()};
$('share').onclick=async()=>{
 pause();href();
 try{await navigator.clipboard.writeText(location.href);toast('已复制此刻的回放链接')}
 catch{toast('请复制地址栏中的回放链接')}
};
function swap(id){
 if(!ui.frames.length||!ui.match.players.some(p=>p.id===id)||id===ui.player.id)return;
 ui.filter='';ui.query='';
 load(ui.match,id,ui.frames[ui.index].tic);
}
function view(mode) {
 pause();setView(mode);showFrame(ui.index,true);
}
function showSetup(m){
 pause();
 if(job){toast('对局正在模拟中，请稍后再开一局。');return}
 setup(async payload=>{
  job=(await api('run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})).id;
  poll(job);
 },m?.id?m:undefined,catalog).catch(failure);
}
let pollTimer;
async function poll(id=null){
 clearTimeout(pollTimer);
 try {
  const status=await api('status');
  if(status.state==='running') {
   job=status.id;
   $('busy').hidden=false;
   const progress=Math.min(1,Math.max(0,status.progress||0));
   $('jobText').textContent='正在模拟对局　'+Math.round(progress*100)+'%　·　完成后打开回放';
   $('busy').querySelector('progress').value=progress;
   pollTimer=setTimeout(()=>poll(job),800);return;
  }
  $('busy').hidden=true;job=null;
  if(id){
   if(status.state==='error')throw Error(status.error||'比赛未完成');
   const all=catalog=await api('matches');
   const match=all.find(m=>m.id===id);
   if(!match)throw Error('未找到新档案，请到对局档案中重试');
   if($('popup').open)$('popup').close();
   await load(match);
  }
 }catch(e){
  job=null;$('busy').hidden=true;
  if(!ui.frames.length)empty(e.message);else toast(e.message);
 }
}

$('signal').onclick=e=>{
 const lane=e.target.closest('button')?.dataset.lane;
 if(!lane||$('workspace').inert)return;
 pause();saveVisit();ui.filter=lane;ui.query='';setTab('history');
};
$('view').onclick=e=>{const mode=e.target.closest('button')?.dataset.view;if(mode)view(mode)};
$('roster').onclick=e=>swap(e.target.closest('button')?.dataset.player);
$('tabs').onclick=e=>{const name=e.target.closest('button')?.dataset.tab;if(name)setTab(name)};
$('readout').onclick=e=>{
 const el=e.target.closest('button');
 if(!el)return;
 if(el.dataset.curve){
  const svg=el.querySelector('svg'),rect=svg.getBoundingClientRect();
  const fraction=svg.contains(e.target)?((e.clientX-rect.left)/rect.width*150-2)/146:1;
  const mark=e.target.closest('circle')?.dataset;
  const r=mark?{episode:mark.mark,tic:mark.sample}:nearestEpisode(ui,el.dataset.curve,fraction);
  if(r)follow({panel:'mind',episode:String(r.episode),tic:r.tic}).catch(failure);
  return;
 }
 if('journal' in el.dataset){
  pause();
  if(ui.tab!=='mind'){saveVisit();setTab('mind')}
  ui.target=evidenceTarget(el.dataset,ui.match);
  if(!spotlight(ui.target))$('journal')?.scrollIntoView({block:'center'});
  href();
 }
 if('option' in el.dataset){
  pause();const i=Number(el.dataset.option);
  ui.detail=ui.detail===i?null:i;renderInspector(ui);href();
  const btn=$('readout').querySelector('[data-option="'+i+'"]');
  btn.focus({preventScroll:true});if(ui.detail!=null)btn.scrollIntoView({block:'center'});
 }
 if(el.matches('[data-panel],[data-find],[data-tic]'))follow(el.dataset).catch(failure);
 if('jump' in el.dataset)seek(Number(el.dataset.jump));
};
$('readout').oninput=e=>{
 if(e.target.id==='filter'||e.target.id==='query'){
  pause();ui.filter=$('filter').value;ui.query=$('query').value;renderInspector(ui);href();
  $('readout').scrollTop=0;
 }
};
$('readout').addEventListener('toggle',e=>{if(e.target.tagName==='DETAILS'&&e.target.open&&ui.playing)pause()},true);
$('play').onclick=play;
$('stage').onclick=play;
$('next').onclick=()=>seek(ui.index+1);
$('prev').onclick=()=>seek(ui.index-1);
$('rate').onchange=()=>{if(ui.playing){pause();play()}};
$('full').onclick=()=>document.fullscreenElement?document.exitFullscreen():$('player').requestFullscreen();
$('scrub').onpointerdown=pause;
$('scrub').oninput=e=>seek(e.target.valueAsNumber);
$('timeline').onpointermove=e=>hoverTimeline(e,ui.frames,ui.rows);
$('timeline').onpointerleave=()=>$('hoverLabel').hidden=true;
$('archive').onclick=()=>{pause();archive((m,list)=>{catalog=list;load(m)},ui.match?.id).catch(failure)};
$('help').onclick=()=>{pause();help()};
$('rematch').onclick=()=>showSetup(ui.match);
document.querySelector('.openSetup').onclick=()=>showSetup();
$('close').onclick=()=>$('popup').close();
document.addEventListener('keydown',e=>{
 if($('popup').open||e.altKey||e.ctrlKey||e.metaKey||e.target.matches('input:not(#scrub),select,textarea'))return;
 if(!ui.frames.length||$('workspace').inert)return;
 const step=e.shiftKey?Math.round(ui.match.fps):1;
 const key=e.key.toLowerCase();
 if(key===' '&&e.target.matches('button,summary'))return;
 if(key===' ')play();
 else if(key==='arrowleft')seek(ui.index-step);
 else if(key==='arrowright')seek(ui.index+step);
 else if(key==='home')seek(0);
 else if(key==='end')seek(ui.frames.length-1);
 else if(key==='m')view(ui.mode==='map'?'pov':'map');
 else if(key==='f')$('full').click();
 else if(key==='?'&&!document.fullscreenElement)$('help').click();
 else if(/^[1-5]$/.test(key))swap('P'+key);
 else return;
 e.preventDefault();
});
new ResizeObserver(()=>{
 if(!ui.frames.length)return;
 timeline(ui.frames,ui.rows);
 drawMaps(ui.index);thread();
}).observe($('player'));

async function start(){
 try{
  const list=catalog=await api('matches');
  const chosen=params.has('match')?list.find(m=>m.id===params.get('match')):list[0];
  if(params.has('match')&&!chosen){
   empty('链接中的场次没有可回放的档案。请从「对局档案」选择已有录像。');
   poll();return;
  }
  if(chosen){
   const offset=(Number(params.get('tic'))-chosen.first_tic)/chosen.step;
   if((params.has('p')&&!chosen.players.some(p=>p.id===params.get('p')))||
      (params.has('tic')&&(!Number.isInteger(offset)||offset<0||offset>=chosen.frames))){
    empty('这条链接没有对应的席位或采样帧，请在「对局档案」中重新定位。');
    poll();return;
   }
  }
  if(chosen)await load(chosen,params.get('p'),params.has('tic')?Number(params.get('tic')):null,true);
  else empty('设置不同性格的选手，赛后可以逐帧查看每个人的思维轨迹。');
  if(!embedded)poll();
 }catch(e){failure(e)}
}
if(embedded){
 embedded.locate=(tic,tab,episode)=>{
  if(!ui.match||$('workspace').inert)return;
  pause();saveVisit();
  return go({match:ui.match,person:'P1',tic,tab,compare:true,mode:'pov',
    target:episode==null?{}:{episode:String(episode)},detail:tab==='intent'?0:null,
    filter:'',query:''}).catch(failure);
 };
 embedded.jump=tic=>{
  if(!ui.match||$('workspace').inert)return;
  if(ui.player.id!=='P1')return load(ui.match,'P1',tic,false,{tab:'intent',mode:'pov',compare:true});
  pause();ui.compare=true;ui.detail=null;setView('pov');setTab('intent',false);
  showFrame(nearest(ui.frames,tic),true);
 };
 embedded.pause=pause;
}
start();

