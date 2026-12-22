import {$,esc,icon,maps,keys,badge,time,date,hue} from './graphics.js';

const models={'v2':'V2 · 标准','v3-15':'V3 · 初值 15','v3-0':'V3 · 初值 0'};
const revision=policy=>policy?.match(/^square-product\/(\d+)$/)?.[1];
export function modelBadge(m){
 if(!m.model?.startsWith('v3'))return '';
 const policy=m.config?.growth,n=revision(policy);
 return '<small class="model" title="'+esc(policy)+'">'+esc(models[m.model]||m.model)+(n?' · 归因 '+n:'')+'</small>';
}

export async function api(url,options) {
 if(window.mindtraceReplay)return window.mindtraceReplay.read(url);
 const res=await fetch('/api/'+url,{cache:'no-store',...options});
 const payload=await res.json();
 if(!res.ok) throw new Error(payload.error||'读取失败 ('+res.status+')');
 return payload;
}
function dialog(kind,title,content) {
 $('popup').className=kind;
 $('popup').querySelector('h2').textContent=title;
 $('sheet').innerHTML=content;$('sheet').scrollTop=0;
 if(!$('popup').open)$('popup').showModal();
}
const presets=[
 ['余烬',.8,.95,.88,.18,.22],
 ['静海',.87,.35,.57,.88,.92],
 ['夜航',.45,.56,.94,.44,.53],
 ['白昼',.24,.72,.3,.6,.2],
 ['银杏',.73,.6,.4,.55,.86]
];
function playerLine(i,p) {
 const id='P'+(i+1);
 return '<fieldset style="--hue:'+hue(id)+'"><div>'+badge(id)+
  '<input class="name" maxlength="12" aria-label="'+id+' 名字" required pattern=".*\\S.*" value="'+esc(p.name)+'">'+
  '<button type="button" class="icon random" title="随机性格" aria-label="随机性格">'+icon('dice')+'</button></div>'+
  Object.entries(keys).map(([k,label])=>'<label><span>'+label+'</span><b>'+Math.round(p.traits[k]*100)+'</b><input type="range" name="'+k+'" aria-label="'+id+' '+label+'" value="'+Math.round(p.traits[k]*100)+'" min="0" max="100"></label>').join('')+
  '<button type="button" class="icon remove" aria-label="移除选手" title="移除选手">'+icon('x')+'</button></fieldset>';
}
function preset(i){
 const [name,...v]=presets[i];return {name,traits:Object.fromEntries(Object.keys(keys).map((k,j)=>[k,v[j]]))};
}
function readPlayers(){
 return Array.from($('players').children,node=>({name:node.querySelector('.name').value.trim(),traits:Object.fromEntries(
  Object.keys(keys).map(k=>[k,node.querySelector('[name="'+k+'"]').valueAsNumber/100]))}));
}
function showPlayers(list){
 $('players').innerHTML=list.map((p,i)=>playerLine(i,p)).join('');
 $('players').querySelectorAll('.remove').forEach(b=>b.disabled=list.length<=2);
 $('add').disabled=list.length>=5;
}
let draft=null;
export async function setup(run,m,catalog=[]) {
 // The one pre-audit calibration run has no continuation protocol.
 const careers=(await api('careers')).map(c=>{
  if(!c.model?.startsWith('v3')||c.growth)return c;
  const latest=catalog.find(item=>item.id===c.matches?.at(-1));
  return {...c,growth:latest?.config?.growth};
 }).filter(c=>c.growth!=='square-product/1');
 const base=m||draft||{map:'map01',seed:42,seconds:30,players:[0,1,2].map(preset)};
 const options=Object.entries(maps).map(([k,name])=>'<option value="'+k+'" '+(k===base.map?'selected':'')+'>'+name+' · '+k.toUpperCase()+'</option>').join('');
 dialog('setup',m?'沿用配置':'新建对局',
 '<form id="form"><div class="path"><label>参赛方式<select id="career"><option value="">独立比赛</option><option value="new">开启新生涯</option>'+
  careers.map(c=>'<option value="'+esc(c.id)+'">继续 · '+esc(c.name)+' · 第 '+(1+c.round)+' 场</option>').join('')+'</select></label>'+
 '<label>心智模型<select id="model" name="model">'+Object.entries(models).map(([key,name])=>'<option value="'+key+'">'+name+'</option>').join('')+'</select></label>'+
 '<label id="career-name" hidden>生涯名称<input name="career_name" maxlength="32" placeholder="可选"></label>'+
 '<button class="link" type="button" id="rotate" hidden>轮换席位</button></div><div class="config"><label>场地<select name="map">'+options+'</select></label>'+
 '<label>时长（秒）<input type="number" required min="10" max="120" name="seconds" value="'+Math.max(10,Math.min(120,Math.round(base.seconds)))+'"></label>'+
 '<label>种子<input type="number" step="1" min="0" max="2147483647" required name="seed" value="'+base.seed+'"></label></div>'+
 '<p class="hint" id="modelNote"></p><h3>选手与性格 <small>2 – 5 人</small><button type="button" class="link" id="restore">恢复初始配置</button></h3>'+
 '<div id="players"></div><button id="add" type="button">'+icon('plus')+'添加选手</button>'+
 '<p class="hint">距离感越高，越偏好远距离交战。数值均为百分制。<span id="boundary"></span></p>'+
 '<div class="foot"><span id="hint">比赛将由本机模拟，结束后自动打开回放。</span><button class="cta" id="launch">'+icon('play')+'开始比赛</button></div></form>');
 showPlayers(base.players);
 const form=$('form');
 $('add').onclick=()=>{
  const p=readPlayers();
  showPlayers([...p,preset(presets.findIndex(([n])=>!p.some(s=>s.name===n)))]);
 };
 let continuing=null,seats=[],choices=base.players;
 const initial=Object.hasOwn(models,base.model)?base.model:'v2';
 let model=initial;
 $('model').onchange=()=>{
  if(!continuing)model=$('model').value;
  const n=revision(continuing?.growth);
  $('modelNote').textContent=continuing?'沿用这段生涯的模型与上场末的欲望。'+(n?'归因版本为 '+n+'。':''):
   model==='v2'?'标准模型按事件更新欲望。':'研究模型按经历评价欲望。四项欲望从相同初值出发，零表示没有额外偏好。新建使用归因版本 3。';
 };
 function renderRoster(){
  $('model').value=continuing?continuing.model||'v2':model;
  $('model').disabled=!!continuing;
  $('model').onchange();
  showPlayers(continuing?seats:choices);
  for(const el of $('players').querySelectorAll('input,button'))el.disabled=!!continuing||el.disabled;
  $('add').hidden=!!continuing;
  $('rotate').hidden=!continuing;
  $('career-name').hidden=$('career').value!=='new';
  $('boundary').textContent=continuing?'延续上场的心智与人物记忆。名单与性格固定，可轮换席位。':
   $('career').value?'保留心智与人物记忆，赛后可再次选择这段生涯。':'独立比赛从空白记忆开始。';
 }
 $('career').onchange=()=>{
  if(!continuing)choices=readPlayers();
  continuing=careers.find(c=>c.id===$('career').value);
  seats=continuing?[...continuing.players]:[];
  renderRoster();
 };
 $('rotate').onclick=()=>{seats.push(seats.shift());renderRoster()};
 $('restore').onclick=()=>{
  model=initial;choices=base.players;seats=continuing?[...continuing.players]:[];
  renderRoster();
 };
 if(m?.career&&careers.some(c=>c.id===m.career))$('career').value=m.career;
 $('career').onchange();
 form.oninput=e=>{
  if(e.target.type==='range')e.target.previousElementSibling.textContent=e.target.value;
 };
 $('players').onclick=e=>{
  const b=e.target.closest('button');
  if(!b)return;
  const row=b.closest('fieldset');
  if(b.matches('.random'))for(const input of row.querySelectorAll('[type=range]')){
   input.value=Math.floor(Math.random()*101);input.dispatchEvent(new Event('input',{bubbles:true}));
  }
  if(b.matches('.remove'))showPlayers(readPlayers().filter((p,i)=>$('players').children[i]!==row));
 };
 form.onsubmit=async e=>{
  e.preventDefault();
  if($('launch').disabled)return;
  const fields=form.elements;
  const payload={map:fields.map.value,seconds:fields.seconds.valueAsNumber,seed:fields.seed.valueAsNumber,players:readPlayers()};
  if(!continuing)payload.model=model;
  if(payload.players.some(p=>!p.name)){ $('hint').textContent='请填写选手名';return }
  if(continuing){payload.career=continuing.id;payload.players=seats.map(({uid})=>({uid}))}
  else if($('career').value==='new'){payload.career='new';payload.career_name=fields.career_name.value.trim()}
  const launch=$('launch'),hint=$('hint');
  launch.disabled=true;
  try{await run(payload);if(!continuing)draft=payload;$('popup').close()}
  catch(err){hint.textContent=err.message;launch.disabled=false}
 };
}
export async function archive(open,current) {
 dialog('archive','对局档案','<p class="hint">正在读取本地比赛…</p>');
 const matches=await api('matches');
 if(!$('popup').classList.contains('archive'))return;
 const item=m=>{
  const results=m.players.map(p=>'<span>'+badge(p.id)+' '+esc(p.name)+' <b>'+p.frags+'</b></span>').join('');
  let note='';
  if(m.selection){
   const s=m.selection,prior=matches.find(a=>a.id===s.archive);
   const who=(match,uid)=>esc(match?.players.find(p=>p.uid===uid)?.name||'资料缺失');
   note='<div class="lineage">赛前选拔　'+who(prior,s.retired)+' 退役 · '+who(m,s.newcomer)+
    ' 加入　继承自 '+who(prior,s.parent)+' · '+esc(keys[s.gene]||s.gene)+' '+(s.step>0?'+':'')+Math.round(s.step*100)+
    ' · 心智从头开始</div>';
  }
  return '<button class="matchrow" data-id="'+esc(m.id)+'"><div><strong>'+esc(maps[m.map]||m.map)+'</strong>'+modelBadge(m)+
   (m.career?'<small>'+esc(m.career_name)+' · 第 '+Number(m.round)+' 场'+(m.video?' · 录像':' · 仅轨迹')+'</small>':'')+(current===m.id?'<small class="viewed">当前对局</small>':'')+'<time>'+date(m.created)+'</time></div>'+
   '<div class="scores">'+results+'</div>'+note+'<small>'+m.players.length+' 人　·　'+Math.round(m.seconds)+' 秒　·　种子 '+esc(m.seed)+'　·　'+esc(m.id)+'</small></button>';
 };
 $('sheet').innerHTML='<div class="filters"><input type="search" placeholder="地图、选手、生涯、模型或编号" aria-label="查询档案" id="search"><small>终局分数</small></div><div id="games"></div>';
 $('search').oninput=()=>{
  const query=$('search').value.trim().toLowerCase();
  const visible=matches.filter(m=>[m.id,m.map,maps[m.map],m.seed,m.created,m.career_name,m.model,models[m.model],m.config?.growth,...m.players.map(p=>p.name)].join(' ').toLowerCase().includes(query));
  $('games').innerHTML=visible.map(item).join('')||'<p class="hint">没有匹配的对局。</p>';
 };
 $('search').oninput();
 $('games').onclick=e=>{
  const id=e.target.closest('button')?.dataset.id;
  if(id){$('popup').close();open(matches.find(m=>m.id===id),matches)}
 };
}
export function help(){
 dialog('help','回放与快捷键',
  '<p>V3 对局中，打开「心智」点曲线可回到最近的经历标记。点「全场经历」可浏览同一刻的多次变化及证据不足的记录。用「返回」逐步回到原选择。</p>'+
  '<p>「变化」沿用原始记录中的「改善」。曲线显示到采样刻为止的全部经历，纵轴分别放大。查看「证据与评价原值」可核对估计口径及精度。</p>'+
  '<p>时间轴上的三行标记分别对应选择变化、记忆变化和角色经历。拖动指针或点击时间线记录，可回到相应的实录帧。</p>'+
  '<p>决策列表按效用分排序，点击可查看各项加减分。观战地图里的箭头表示朝向，扇形只示意方向。精确的选手位置仅用于观战核对。</p>'+
  '<p>认知地图只显示已知位置，虚线为记忆中的位置。在「记忆」里点追溯，查看同一对象如何被注意、想起或遗忘。暂停后复制地址栏链接，即可在本机重新打开该帧。</p>'+
  [['空格','播放或暂停'],['← / →','前一帧或后一帧'],['Shift + ← / →','后退或前进一秒'],['1 – 5','切换选手'],['M','第一视角 / 观战地图'],['F','全屏'],['?','快捷键与帮助']].map(([k,v])=>'<p class="key"><kbd>'+k+'</kbd>'+v+'</p>').join(''));
}

