import {choices,compare,mind,memoryLinks,label as human} from './evidence.js';
import {$, esc, icon, keys, badge} from './graphics.js';
import {explainChange,description,labels,position,weapon,bearing,lanes,historyRows} from './events.js';
const faint=text=>'<p class="hint">'+text+'</p>';
const title=(label,n='',tail='',section='')=>'<h3'+(section?' data-section="'+section+'"':'')+'>'+label+' <small>'+n+'</small>'+tail+'</h3>';
const line=(a,b)=>'<div class="pair"><span>'+a+'</span><div>'+b+'</div></div>';
const pct=x=>Math.round(100*x)+'%';
const ref=id=>id?'<small class="ref">'+esc(id)+'</small>':'';
const label=o=>esc(o.name||labels[o.kind]||o.kind)+((o.name||'').includes(o.id)?'':' '+ref(o.id));
const badgeHistory=(id,text='追溯')=>'<button class="link" '+(!id?'data-filter="memory" ':'')+'data-find="'+esc(id)+'">'+text+' '+icon('arrow')+'</button>';

export function subject(player) {
 return '<div class="person">'+badge(player.id)+'<strong>'+esc(player.name)+'</strong><span id="tic"></span></div>'+
  '<div class="traits">'+Object.entries(keys).map(([key,name])=>{
   const v=player.traits[key];
   return '<div><span>'+name+'</span><b>'+Math.round(v*100)+'</b><div class="bar"><em style="width:'+pct(v)+'"></em></div></div>';
  }).join('')+'</div>';
}
export function hud(f,p,mode){
 const me=f.self;
 if(mode==='map')return '<div class="obsScores">'+f.world.map(o=>'<span>'+badge(o.id)+(o.dead?'阵亡':icon('health')+Math.max(Math.round(o.hp),0)+' HP')+'　'+o.frags+' 分</span>').join('')+'</div>';
 return '<div class="povstatus"><span>'+icon('health')+'<b class="'+(me.hp<30?'danger':'')+'">'+Math.max(0,Math.round(me.hp))+'</b></span>'+
  '<span>'+icon('armor')+me.armor+'</span><span>'+icon('ammo')+esc(weapon(me.weapon))+'　'+(me.ammo<0?'—':me.ammo)+'</span></div>'+
  '<div class="round">'+me.frags+' 分 <i></i> '+me.deaths+' 死亡</div>';
}

function intent(f,detail,index,isLast,observer,next,precise) {
 const b=f.brain, body=f.body, o=b.options;
 const object=id=>id?'<small title="'+esc(id)+'" class="ref">'+human(b,id,index)+'</small>':'';
 let s='<div class="intent"><div><span>本次目标</span><strong>'+esc(b.goal)+'</strong> '+object(b.target)+'</div>'+
  icon('arrow')+'<div><span>采用办法</span><strong>'+esc(b.tactic)+'</strong> '+object(b.focus)+
  (b.via?'<br>途经 '+object(b.via):'')+'</div></div>';
 s+=choices(f,index);
 if(o.length)s+=title('选择对照',o.length,'<span class="end">得分　　差值　</span>','options')+compare(f,index,detail,precise);
 else s+='<p class="hint" data-section="options">本帧未记录候选行动。</p>';
 if(b.rejected.length)s+='<details><summary>未参与评分 · '+b.rejected.length+'</summary>'+b.rejected.map(x=>faint(esc(x))).join('')+'</details>';
 s+=title('身体执行','','','body')+line('移动',esc(body.move))+line('视线',esc(body.aim))+line('武器',esc(body.weapon));
 s+=line('开火请求',b.fire?'是':'否')+line('攻击指令',f.action[0]?'按下':'松开')+
  line('提交引擎',f.submitted===false||isLast?'末帧未提交':f.submitted?'是':'旧档未标记');
 s+=faint('攻击指令无法证明实际发射或命中。本帧收到的消息发生在当前决定之前。');
 if(observer&&next){
  s+=title('观战核对','下一次采样 · 不作因果推断');
  const events=next.truth.filter(e=>e.actor===f.self.id&&['fire','damage','kill'].includes(e.type));
  s+=events.map(e=>line('T '+e.tic,esc(description(e)))).join('')||faint('此段未记录该选手发射或造成伤害。');
 }
 if(body.trigger){
  const t=body.trigger;
  s+=line('扳机判断',esc(t.reason))+(t.error==null?'':line('偏差 / 容差',t.error.toFixed(1)+'° / '+t.tolerance.toFixed(1)+'°'));
  s+='<details><summary>开火条件</summary>'+t.gates.map(g=>line(esc(g.label),g.ok?'通过':'未通过')).join('')+'</details>';
 }
 if(body.feedback||f.feedback)s+=line('上一步反馈',esc(body.feedback||f.feedback));
 if(body.paths?.length) {
  s+=title('闪避路线');
  for(const p of body.paths)s+=line(esc(p.name)+(p.chosen?' · 采用':''),[p.open?'畅通':'受阻',p.losesSight?'丢失射界':'',p.score!=null?'得分 '+p.score:''].filter(Boolean).join(' · '));
 }else if(body.dodge?.length) s+=line('闪避评估',body.dodge.map(esc).join('<br>'));
 return s;
}
function senses(f,observer) {
 const {brain:b,self:m}=f;
 const active=b.attention.filter(a=>a.weight>0),ignored=b.attention.filter(a=>!a.weight);
 const att=a=>'<div class="att" data-object="'+esc(a.id)+'"><div><b>'+label(a)+'</b><span>'+esc(a.source)+' · '+Number(a.priority).toFixed(1)+'</span>'+
  '<strong>'+(a.weight?a.weight+'%':'未入选')+'</strong></div><p>'+esc(a.why)+'</p></div>';
 let s=title('注意分配',active.length,'<span class="end">来源 · 优先级　权重</span>');
 if(!active.length)s+=faint('没有进入注意槽位的对象。');
 s+=active.map(att).join('');
 if(ignored.length)s+=title('未分到注意',ignored.length)+ignored.map(att).join('');
 s+=title('视野内',f.visible.length);
 for(const o of f.visible){
  const status=[o.injury,weapon(o.weapon),o.kind==='enemy'&&o.yaw!=null&&'朝'+bearing(o.yaw),position(o)].filter(x=>x&&x!=='空手');
  s+='<div class="observed" data-object="'+esc(o.id)+'"><div><b>'+label(o)+'</b>'+badgeHistory(o.id)+'</div><small>'+status.map(esc).join(' · ')+'</small></div>';
 }
 if(!f.visible.length)s+=faint('当前没有识别到对象。');
 s+=title('此刻收到的事件',f.events.length);
 s+=f.events.map((o,j)=>'<div data-event="'+j+'">'+line('T '+o.tic,esc(description(o)))+'</div>').join('')||faint('这一步没有新消息。');
 s+=title('自身状态','','','status')+line('位置',position(m)+'　朝'+bearing(m.yaw))+line('生命 / 护甲',Math.max(m.hp,0)+' / '+m.armor)+line('武器',esc(weapon(m.weapon))+'　弹药 '+m.ammo);
 if(b.episodes&&m.weapons){
  s+='<div class="inventory">'+line('武器槽',Object.entries(m.weapons).map(([slot,n])=>
   esc(slot)+' · '+esc(weapon(slot))+'　'+(n<0?'不耗弹':esc(n)+' 发')).join('<br>'))+'</div>';
  if('2' in m.weapons&&'4' in m.weapons)s+=faint('手枪与机枪共用弹药。');
 }
 if(f.brain.basis){
  const a=f.brain.basis;
  s+=title('评估输入')+line('偏好距离',Number(a.ideal).toFixed(1))+line('压力',Number(a.pressure).toFixed(2))+
    line('风险系数',Number(a.risk).toFixed(2))+line('脆弱度',Number(a.vulnerability).toFixed(2));
  for(const [k,v] of Object.entries(a.needs||{}))s+=line(esc(k),'需求 '+pct(v));
 }
 if(observer) {
  s+=title('观战核对','不参与角色决策');
  for(const t of f.truth||[])s+=line('T '+t.tic,esc(description(t))+' '+position(t));
  for(const o of f.world)s+=line(badge(o.id),position(o)+' · '+(o.dead?'阵亡':Math.max(0,o.hp)+' HP · '+esc(weapon(o.weapon))));
 }
 return s;
}
function memory(f,cfg,index) {
 const b=f.brain;
 let s=title('这一步的变化','',badgeHistory('','全部变化'))+(b.changes.map(t=>'<p class="change">'+esc(explainChange(t))+'</p>').join('')||faint('没有新的插入、回忆或遗忘。'));
 for(const [id,count] of Object.entries(f.absence||{})){
  s+=line(esc(id),'连续未见 '+count+' / '+cfg.absence_samples+
   (f.gone.includes(id)?' · 推断原位已空':' · 暂留记忆'));
 }
 s+=title('一级记忆',b.memory.length+' / '+(cfg?.slots??12));
 if(!b.memory.length)s+=faint('近期经历仍为空。');
 const slot=(m,i,exp=false)=>{
  const meta=[m.detail,m.count+' 次经历'];
  const summary=!exp&&m.seen==null?'无位置':exp?(m.kind==='enemy'&&m.danger!=null?'危险 '+pct(m.danger):''):'可信 '+pct(m.confidence);
  return '<article class="slot" data-object="'+esc(m.id)+'"><small>'+String(i+1).padStart(2,'0')+'</small><div><b>'+(m.kind==='enemy'?human(b,m.id,index):label(m))+'</b><p>'+meta.filter(Boolean).map(esc).join(' · ')+'</p><div class="steps">'+memoryLinks(m,f,index)+'</div></div><div><small>'+summary+'</small>'+badgeHistory(m.id)+'</div></article>';
 };
 s+=b.memory.map((m,i)=>slot(m,i)).join('')+title('二级经验',b.experience.length+' / '+(cfg?.depth??24));
 s+=b.experience.map((m,i)=>slot(m,i,true)).join('')||faint('还没有晋升的经验。');
 return s;
}

export const detailKey=d=>d.dataset.key||d.querySelector('summary').textContent;

export function renderInspector(ui,newTab=false) {
 const {frames,index,tab,rows,mode,query,filter,detail}=ui;
 if(!frames.length)return;
 const f=frames[index],pane=$('readout'), observer=mode==='map';
 $('tic').textContent='TIC '+String(f.tic).padStart(4,'0');
 $('hud').innerHTML=hud(f,ui.player,mode);
 if(tab==='history'){
  if(newTab||!$('logRows')){
   pane.innerHTML='<div class="filters"><input type="search" placeholder="搜索血包、回忆、P2…" id="query" aria-label="搜索轨迹" value="'+esc(query)+'"><select id="filter" aria-label="筛选事件"><option value="">全部事件</option>'+
    Object.entries(lanes).filter(([k])=>(observer||k!=='truth')&&(k!=='growth'||f.brain.episodes)).map(([k,v])=>'<option value="'+k+'" '+(k===filter?'selected':'')+'>'+v[0]+'</option>').join('')+'</select></div><div id="logRows"></div>';
  }
  const list=$('logRows');
  if(ui.playing&&list.childElementCount){
   list.querySelectorAll('.on').forEach(b=>b.classList.remove('on'));
   list.querySelectorAll('[data-index="'+index+'"]').forEach(b=>b.classList.add('on'));
  } else list.innerHTML=historyRows(rows,frames,index,filter,query,observer);
  if(newTab){const near=list.querySelector('.on')||Array.from(list.children).findLast(el=>+el.dataset.index<=index);pane.scrollTop=Math.max(0,(near?.offsetTop??0)-pane.clientHeight*.35)}
  return;
 }
 const open=Array.from(pane.querySelectorAll('details[open]'),detailKey),top=pane.scrollTop;
 pane.innerHTML=tab==='intent'?intent(f,detail,ui.evidence,index===frames.length-1,observer,frames[index+1],ui.match.config?.precise_scores):tab==='sense'?senses(f,observer):tab==='mind'?mind(ui):memory(f,ui.match.config,ui.evidence);
 if(open.length&&!newTab)for(const d of pane.querySelectorAll('details'))if(open.includes(detailKey(d)))d.open=true;
 pane.scrollTop=newTab?0:top;
}

