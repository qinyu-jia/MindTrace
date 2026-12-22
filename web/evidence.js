// Pure archive adapter. Role summaries intentionally accept no observer inputs.
import {esc,icon,signed} from './graphics.js';
import {explainChange,description} from './events.js';
import {locator,link,sourceLink} from './refs.js';
import {growthIndex,growthCharts,growthRecords,driveName} from './growth.js';
const pct=x=>Math.round(x*100)+'%';
const mark=(k,v)=>'<span>'+esc(k)+' <b>'+esc(v)+'</b></span>';
export function evidenceIndex(frames,players=[],pastMatches=[]){
 const first=new Map(),writes=new Map();
 for(const frame of frames){
  for(const c of frame.visible)if(!first.has(c.id))first.set(c.id,frame.tic);
  for(const change of frame.brain.changes){
   const id=change.match(/^写入 \[([^\]]+)\]/)?.[1];
   if(id&&!writes.has(id))writes.set(id,frame.tic);
  }
 }
 // Translate only the dormant identities already present in role memory.
 // Historical names are not evidence of current participation or seat.
 const names=new Map(players.map(p=>[p.id,p.name]));
 for(const m of pastMatches)for(const p of m.players)if(p.uid)names.set('@'+p.uid,p.name);
 return {first,writes,names,growth:growthIndex(frames)};
}
export function label(b,id,index){
 if(!id)return '';
 if(id.startsWith('@'))return '<span title="'+esc(id)+'">'+esc(index?.names.get(id)||'过去的对手')+' <small>往局记忆 · 尚未认出</small></span>';
 if(index?.names.has(id))return esc(index.names.get(id))+' <small>'+esc(id)+'</small>';
 const item=b.attention.find(a=>a.id===id)||b.memory.find(m=>m.id===id);
 if(!item)return esc(id);
 return esc(item.name)+(id.includes('@')?' <small>'+esc(id.split('@')[1])+'</small>':'');
}
export function memoryLinks(m,f,index){
 if(m.origin)return sourceLink({...m.origin,id:m.id,label:'形成'},f,'memory')+
  (m.sight?sourceLink({...m.sight,id:m.id,label:'最后观察'},f,'sense'):'')+
  (m.exchange_ref?sourceLink({...m.exchange_ref,id:m.id,label:'交锋'},f,'mind'):'')+
  (m.recalled>0?link('主动回忆','memory',m.recalled,'',{id:m.id}):'');
 const seen=m.seen,first=index.first.get(m.id),written=index.writes.get(m.id);
 return (first!=null&&first<=f.tic?link('首次目击','sense',first):'')+
  (written!=null&&written<=f.tic?link('首次写入','memory',written):'')+
  (seen>0&&seen<=f.tic?link('最后观察','sense',seen):'')+
  (m.recalled>0?link('主动回忆','memory',m.recalled):'');
}
function trail(f,v,index){
 const b=f.brain,key=v.focus||v.target;
 const a=b.attention.find(x=>x.id===key),m=b.memory.find(x=>x.id===key);
 const related=b.changes.filter(s=>key&&s.includes('['+key+']'));
 const recorded=v.refs?.length;
 let html='<div class="trail"><div class="overline">'+icon('memory')+
  (recorded?'选择依据 · 已记录':'相关线索 · 旧档未记录直接引用')+'</div>';
 if(recorded){
  const highlights=v.refs.filter(r=>/意图|记忆形成|危险|欲望/.test(r.label));
  const primary=(highlights.length?highlights:v.refs).slice(0,4);
  const rest=v.refs.filter(r=>!primary.includes(r));
  const links=refs=>'<div class="steps">'+refs.map(r=>sourceLink(r,f)).join('')+'</div>';
  html+=links(primary);
  if(rest.length)html+='<details><summary>其余 '+rest.length+' 条依据</summary>'+links(rest)+'</details>';
 }
 if(a)html+='<div class="prompt">'+label(b,key,index)+' <span>来自'+esc(a.source)+' · 注意第 '+a.rank+' 位 · 权重 '+a.weight+'%</span></div>';
 html+='<div class="steps">'+(m&&!recorded?memoryLinks(m,f,index):'')+
  (key?link('对象历史','history',null,key):'')+link('感知与自身','sense')+'</div>';
 if(v.via)html+='<div class="steps">'+link('补给历史','history',null,v.via)+'</div>';
 if(related.length)html+=related.map(c=>'<p>'+(c.startsWith('回忆')?'选择后 · ':'')+esc(explainChange(c))+'</p>').join('');
 return html+'</div>';
}
function termLink(name,v,f){
 // Only expose known links. Aggregate refs are kept with the whole candidate.
 const refs=v.refs||[];
 const kind=name.split('·')[1];
 if(name==='顺路补给'||name==='补给'){
  const item=name==='顺路补给'?v.via:v.focus||v.target;
  const fact=refs.find(r=>item&&r.id===item&&['眼前','记忆中的线索'].includes(r.label));
  return fact?sourceLink({...fact,label:name+' · '+(fact.label==='眼前'?'眼前':'记忆')},f,'sense'):esc(name);
 }
 const source=kind?refs.find(r=>r.label===kind+'意图形成'):
  refs.find(r=>r.label===({注意:'注意排序',切换:'上次决定',伤势:'眼前',
   距离:'自身状态与性格',安全:'自身状态与性格',风险:'自身状态与性格',
   暴露:'自身状态与性格',缩距:'自身状态与性格',拉开:'自身状态与性格'})[name]);
 return source?sourceLink({...source,label:name},f):esc(name);
}
function candidateDetails(v,w,f,index,precise){
 const first=v===w;
 let s='<div class="terms"><p>'+esc(v.why)+'</p>';
 if(precise){
  const exact=x=>String(x);
  s+='<details class="precision"><summary>原始得分 · '+v.score.toFixed(5)+'</summary>'+
   '<p>排序使用未舍入分数。列表仅显示一位小数。</p>'+
   Object.entries(v.terms).map(([k,t])=>'<div class="pair"><span>'+esc(k)+'</span><b>'+exact(t)+'</b></div>').join('')+
   '<div class="pair"><span>总分</span><b>'+exact(v.score)+'</b></div>'+
   (first?'':'<div class="pair"><span>与首位相差</span><b>'+exact(w.score-v.score)+'</b></div>')+'</details>';
 }
 if(!first){
  s+='<p class="termTable"><span>分项</span><span>已选</span><span>此项</span></p>';
  for(const k of new Set([...Object.keys(w.terms),...Object.keys(v.terms)])){
   const cell=t=>t==null?'<span>—</span>':'<b class="'+(t<0?'neg':'pos')+'">'+signed(t)+'</b>';
   s+='<div class="termTable">'+termLink(k,v,f)+cell(w.terms[k])+cell(v.terms[k])+'</div>';
  }
 }else s+='<div class="tags">'+Object.entries(v.terms).map(([k,n])=>'<span>'+termLink(k,v,f)+' <b>'+signed(n)+'</b></span>').join('')+'</div>';
 if(v.support?.length){
  s+='<p>意图贡献</p>';
  for(const r of v.support){
   const sources=(v.refs||[]).filter(ref=>ref.id===r.target&&['意图形成','意图强化','欲望依据'].some(k=>ref.label===r.kind+k));
   s+='<div class="tags">'+mark(r.kind+' '+(r.target||'')+' · '+pct(r.strength)+' · 基数 '+Number(r.benefit).toFixed(2),signed(r.points))+'</div>';
   if(sources.length)s+='<div class="steps">'+sources.map(ref=>sourceLink(ref,f,'mind')).join('')+'</div>';
  }
 }
 if('fire' in v)s+='<p>计划 · '+[v.destination&&'前往 '+v.destination.map(Math.round).join(', '),
  v.look&&'看向 '+v.look.map(Math.round).join(', '),v.fire?'请求开火':'未请求开火'].filter(Boolean).join('　')+'</p>';
 if(!first)s+=trail(f,v,index);
 return s+'</div>';
}
export function choices(f,index){
 const {brain:b,self}=f,[w,r]=b.options;
 if(!w)return '';
 const key=w.focus||w.target,gap=r?w.score-r.score:null;
 const action=key?esc(w.tactic)+' '+label(b,key,index)+(w.via?' · 途经 '+label(b,w.via,index):''):esc(w.why||w.goal);
 let s='<div class="thought"><div class="overline">'+icon('pulse')+'实录选择 · 当前生命 '+Math.max(0,Math.round(self.hp))+'</div><p>'+action+'</p>';
 const tie=b.journal?.find(j=>j.phase==='选择'&&j.tie);
 const difference=gap>0&&gap<.1?Number(gap.toPrecision(3)):gap?.toFixed(1);
 if(r)s+='<small>'+(gap===0?(tie?'与第二项同分，按生成顺序选中。':'与第二项同分，记录中排在首位。'):'比「'+esc(r.tactic)+' '+label(b,r.focus||r.target||r.goal,index)+(r.via?' · 途经 '+label(b,r.via,index):'')+'」高 '+difference+' 分。')+'</small>';
 const trigger=f.body?.trigger;
 if(trigger?.requested&&!trigger.command)s+='<p class="blocked">'+icon('target')+'已请求开火，'+esc(trigger.reason)+'，未按下攻击键。</p>';
 return s+'</div>'+trail(f,w,index);
}
export function compare(f,index,detail,precise){
 const o=f.brain.options,max=Math.max(1,...o.map(v=>Math.abs(v.score)));
 return '<div class="options">'+o.map((v,i)=>{
  const expanded=detail===i,id=v.focus||v.target;
  return '<button data-option="'+i+'" aria-expanded="'+expanded+'" class="option '+(i===0?'chosen ':'')+(expanded?'show':'')+'">'+
   '<span>'+(i===0?icon('check'):String(i+1).padStart(2,'0'))+'</span><strong>'+esc(v.tactic)+'</strong>'+
   '<span class="target" title="'+esc([id||v.goal,v.via].filter(Boolean).join(' · 途经 '))+'">'+(id?label(f.brain,id,index):esc(v.goal))+
   (v.via?'<br>途经 '+label(f.brain,v.via,index):'')+'</span><div class="bar"><em class="'+(v.score<0?'neg':'')+'" style="width:'+pct(Math.abs(v.score)/max)+'"></em></div>'+
   '<b>'+v.score.toFixed(1)+'</b><span>'+(i===0?'已选':v.score===o[0].score?'同分':o[0].score-v.score<.05?'差&lt;.05':signed(v.score-o[0].score))+'</span>'+icon('chevron')+'</button>'+
   (expanded?candidateDetails(v,o[0],f,index,precise):'');
 }).join('')+'</div>';
}
export function journal(f){
 const rows=f.brain.journal||[];
 return rows.map((r,i)=>'<div class="entry journal" '+locator(r)+'><time>'+String(i+1).padStart(2,'0')+'</time><b>'+esc(r.phase)+'</b><span>'+esc(explainChange(r.text))+
  (r.episode!=null&&f.brain.episodes?.[r.episode]?'<div class="steps">'+link('查看经历','mind',f.tic,'',{episode:r.episode})+'</div>':'')+
  (r.stimulus!=null?'<br><small>欲望 '+pct(r.drive)+' × 相关程度 '+pct(r.relevance)+' → 刺激 '+pct(r.stimulus)+'</small>':'')+
  (r.goal!=null?'<br><small>趋向 '+pct(r.goal)+' · 更新比例 '+Number(r.rate*100).toFixed(2)+'%</small>':'')+
  (r.source&&(r.source.episode!=null||!(r.source.match===f.origin.match&&r.source.tic===f.tic))?'<div class="steps">'+sourceLink({...r.source,label:r.phase==='欲望'?'上次变化':'来源'},f,'mind')+'</div>':'')+
  (r.event!=null&&f.events[r.event]?'<div class="steps">'+link(description(f.events[r.event]),'sense',f.tic,'',{event:r.event})+'</div>':'')+'</span></div>').join('');
}
function careerHistory(ui,frame){
 const uid=ui.player.uid;
 if(!uid||!ui.match.career)return '';
 const history=(ui.prior||[]).filter(m=>m.final_drives?.[uid]).reverse();
 if(!history.length)return '';
 const kinds=['杀戮','求生','交战','改善'];
 const v3=!!frame.brain.episodes;
 const row=(label,drives)=>'<div>'+label+kinds.map(k=>'<span>'+(v3?(drives[k]*100).toFixed(2):pct(drives[k]))+'</span>').join('')+'</div>';
 let s='<details class="lifeList"><summary>沿生涯追溯 · '+history.length+' 场往局</summary>'+
  '<div><b>终局快照</b>'+kinds.map(k=>'<span>'+(v3?driveName(k):k)+'</span>').join('')+'</div>';
 for(const m of history){
  const seat=m.players.find(p=>p.uid===uid);
  const tic=m.first_tic+(m.frames-1)*m.step;
  if(seat)s+=row(link('第 '+m.round+' 场','mind',tic,'',{match:m.id,player:seat.id,uid}),m.final_drives[uid]);
 }
 return s+row('<b>本局此刻</b>',frame.brain.drives)+'</details>';
}
function legacyCharts(ui){
 const {frames,index}=ui,f=frames[index],b=f.brain;
 const colors=['#2665d6','#087f76','#784bb0','#c5543c'];
 const changed=[];
 let s='<h3>四种欲望 <small>局内轨迹 · 0 – 100</small></h3>';
 s+='<div class="drives">'+Object.entries(b.drives).map(([kind,v],i)=>{
  const points=[];
  if(b.drive_sources?.[kind]&&b.drive_sources[kind].match!==f.origin?.match){
   changed.push(sourceLink({...b.drive_sources[kind],label:kind+' · 继承'},f,'mind'));
  }else for(let j=index;j>=0;j--){
   const events=frames[j].brain.journal?.filter(e=>e.phase==='欲望'&&e.kind===kind)||[];
   if(events.length){changed.push(sourceLink({...frames[j].origin,label:events.at(-1).text},f,'mind'));break}
  }
  const stride=Math.max(1,Math.ceil(index/160));
  for(let j=0;j<index;j+=stride)points.push((j*150/index).toFixed(1)+','+(36-34*frames[j].brain.drives[kind]).toFixed(1));
  if(index)points.push('150,'+(36-34*v).toFixed(1));
  const path=points.join(' ');
  return '<button data-find="'+esc(kind)+'" data-filter="mind" title="查找'+esc(kind)+'变化" style="color:'+colors[i]+'"><strong>'+esc(kind)+'</strong><b>'+pct(v)+'</b><svg viewBox="0 0 150 38" preserveAspectRatio="none"><polyline points="'+path+'" fill="none" stroke="currentColor" stroke-width="1.6"/><circle cx="'+(index?148:2)+'" cy="'+(36-34*v)+'" r="2.2" fill="currentColor"/></svg></button>';
 }).join('')+'</div>';
 s+=careerHistory(ui,f);
 s+='<p class="hint">本档未记录 V3 经历，仅显示当时保存的变化。</p>';
 if(changed.length)s+='<h3>最近的变化</h3><div class="steps">'+changed.join('')+'</div>';
 return s;
}
export function mind(ui){
 const f=ui.frames[ui.index],b=f.brain;
 if(!b.drives)return '<p class="hint">本档未记录欲望和共存意图。可在「选择」查看当时的候选与分数。</p>';
 let s=b.episodes?growthCharts(ui)+careerHistory(ui,f)+growthRecords(f,id=>label(b,id,ui.evidence),ui.frames[ui.index-1]):legacyCharts(ui);
 s+='<h3 id="journal">本帧处理顺序 <small>第 '+f.self.life+' 条生命 · T '+f.tic+'</small></h3>'+journal(f);
 s+='<h3>并存意图 <small>'+(b.intents?.length||0)+' · 强度半衰期 '+Number(b.half_life).toFixed(1)+' s</small></h3>';
 s+=(b.intents||[]).map(r=>'<div class="att"><div><b>'+esc(r.kind)+'</b><span>'+label(b,r.target||'未指定对象',ui.evidence)+'</span><strong>'+pct(r.strength)+'</strong></div>'+
  '<div class="steps">'+[r.origin&&sourceLink({...r.origin,id:r.target,kind:r.kind,phase:'意图',label:'形成'},f,'mind'),r.last&&sourceLink({...r.last,id:r.target,kind:r.kind,phase:'意图',label:'更新'},f,'mind'),r.drive_source&&sourceLink({...r.drive_source,kind:r.kind,label:'欲望'},f,'mind')].filter(Boolean).join('')+'</div></div>').join('');
 return s;
}
