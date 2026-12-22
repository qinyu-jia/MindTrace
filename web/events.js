import {$,esc,time,scaleCanvas} from './graphics.js';
import {episodeTitle} from './growth.js';

export const lanes = {
 decision:['选择','#2567da'],
 memory:['记忆','#047f75'],
 event:['经历','#c45444'],
 visual:['目击','#56667e'],
 mind:['动机','#7949ba'],
 growth:['成长','#156b86'],
 action:['执行','#a76816'],
 truth:['观战','#8c487c']
};
export const labels={enemy:'对手',medkit:'医疗包',armor:'护甲',weapon:'武器',ammo:'弹药',rocket:'火箭弹',sound:'声响',hurt:'受伤',pain:'受伤',hit:'命中',death:'死亡',fire:'开火',damage:'受伤',kill:'击杀',respawn:'重生',pickup:'拾取',explosion:'爆炸'};
const directions='东 东北 北 西北 西 西南 南 东南'.split(' ');
export const bearing=yaw=>yaw==null?'方向未知':directions[((Math.round(yaw/45)%8)+8)%8]+'方';
export const position=p=>p.x==null?'':Math.round(p.x)+' , '+Math.round(p.y);
export function weapon(v) {
 return ['空手','拳套','手枪','霰弹枪','机枪','火箭筒','等离子枪','BFG','电锯','双管霰弹枪'][v]??v;
}
export function description(o) {
 const source=o.type==='kill'?'击杀对象 ':o.type==='hit'?'命中对象 ':o.type==='witnessed_death'?'目击对象 ':'来自 ';
 return [o.name||labels[o.type]||o.type, o.actor, o.target&&'→ '+o.target,
  o.source && source+o.source, o.amount!=null && o.amount!==0 && o.amount+' 点',
  o.effective!=null&&'有效 '+o.effective+' HP',o.contribution!=null&&'同生命贡献 '+o.contribution+' HP',
  (o.type==='sound'||o.type==='hurt'||o.type==='pain'||o.yaw!=null) && bearing(o.yaw), o.strength,
 ].filter(Boolean).join(' · ');
}

export const explainChange=s=>s.replace('已确认物品不在原位','判断物品不在原位');

export function indexEvents(frames){
 const rows=[];
 for(const [i,f] of frames.entries()){
  const p=frames[i-1], b=f.brain, a=p?.brain;
  const add=(type,text)=>rows.push({i,type,text,tic:f.tic});
  for(const c of f.visible) if(!p?.visible.some(o=>o.id===c.id))
   add('visual',[c.name||labels[c.kind],'['+c.id+']',c.injury].filter(Boolean).join(' '));
  for(const c of f.events) add('event',description(c));
  const route=b.via?'途经 '+b.via:a?.via?'结束途经 '+a.via:null;
  const decision=[b.goal,b.target,'→',b.tactic,b.focus!==b.target?b.focus:null,route].filter(Boolean).join(' ');
  const changed=!a||['goal','tactic','focus','target','via'].some(k=>a[k]!==b[k]);
  for(const [episode,e] of (b.episodes||[]).entries()){
   rows.push({i,type:'growth',text:episodeTitle(e),tic:f.tic,episode});
  }
  if(b.journal){
   for(const c of b.journal){
    if(c.episode!=null&&b.episodes?.[c.episode])continue;
    if(c.phase==='选择'){if(changed)add('decision',decision);continue}
    add(['记忆','回忆'].includes(c.phase)?'memory':'mind',c.phase+' · '+explainChange(c.text));
   }
  }else{
   // Legacy changes retain the order within the frame. Recall follows selection.
   for(const c of b.changes)if(!c.startsWith('回忆'))add('memory',explainChange(c));
   if(changed)add('decision',decision);
   for(const c of b.changes)if(c.startsWith('回忆'))add('memory',c);
  }
  if(!p||p.action[0]!==f.action[0]||p.body.weapon!==f.body.weapon||f.submitted===false)
   add('action',f.body.weapon+' · 攻击键'+(f.action[0]?'按下':'松开')+(f.submitted===false?' · 未提交':''));
  for(const c of f.truth||[]) add('truth',description(c));
 }
 return rows;
}

// For dense recordings each pixel stores its strongest signal, never invented samples.
export function timeline(frames,rows) {
 const z=scaleCanvas($('events'));
 if(!z||!frames.length) return;
 const {ctx:g,w,h}=z;
 const total=frames.length-1||1;
 const unit=w<480?5:10;
 const step=Math.max(unit,Math.ceil(frames.at(-1).tic/35/(w/66)/unit)*unit);
 const base=frames[0].tic, duration=(frames.at(-1).tic-base)||1;
 for(let t=0;t<duration/35;t+=step) {
  const x=t*35/duration*w;
  g.fillStyle='#ced8e5';g.fillRect(x,15,1,h-14);
  if(x+34<w){g.font='11px Consolas,monospace';g.fillStyle='#62718a';g.fillText(time(t*35,false),x,10)}
 }
 for(let j=0;j<3;j++){
  const key=Object.keys(lanes)[j],a=new Uint8Array(Math.ceil(w)),y=18+j*10;
  g.fillStyle='#edf2f9';g.fillRect(0,y,w,7);
  for(const r of rows){
   if(r.type!==key) continue;
   const x=Math.min(a.length-1,Math.round(r.i*w/total));
   let opacity=160;
   if(key==='memory')opacity=/淘汰|遗忘|晋升|回忆/.test(r.text)?255:88;
   if(key==='event')opacity=/击杀|受伤|死亡|命中|伤害/.test(r.text)?255:68;
   a[x]=Math.max(a[x],opacity);
  }
  g.fillStyle=lanes[key][1];
  for(let x=0;x<a.length;x++) if(a[x]){g.globalAlpha=a[x]/255;g.fillRect(x,y,2,7)}
  g.globalAlpha=1;
 }
}
export function hoverTimeline(e,frames,rows){
 if(!frames.length)return;
 const rect=$('timeline').getBoundingClientRect();
 const x=Math.min(1,Math.max(0,(e.clientX-rect.left)/rect.width));
 const i=Math.round((frames.length-1)*x);
 const key=Object.keys(lanes)[Math.max(0,Math.min(2,Math.floor((e.clientY-rect.top-18)/10)))];
 const exact=rows.find(r=>r.i===i&&r.type===key);
 const tip=$('hoverLabel');
 tip.innerHTML='<b>'+time(frames[i].tic)+'</b> '+esc(exact?.text??frames[i].brain.tactic);
 tip.hidden=false;
 tip.style.left=Math.max(0,Math.min(rect.width-tip.offsetWidth,x*rect.width-tip.offsetWidth/2))+'px';
}
export function historyRows(rows,frames,i,filter,query,observer) {
 const q=query.trim().toLowerCase().replace(/血包/g,'医疗');
 const filtered=rows.filter(r=> (observer||r.type!=='truth') && (!filter||r.type===filter) &&
  (!q||r.text.toLowerCase().replace(/血包/g,'医疗').includes(q)));
 // Large lists are paged around the playhead to keep seeking inexpensive.
 let current=filtered.findLastIndex(r=>r.i<=i);
 const start=Math.max(0,Math.min(filtered.length-200,current-70));
 const chunk=filtered.slice(start,start+200);
 const more=(text,index)=>'<button class="link wide" data-jump="'+filtered[index].i+'">'+text+'</button>';
 return (start?more('较早的 '+start+' 条',Math.max(0,start-90)):'')+
 (chunk.length?chunk.map(r=>{
  const jump=r.episode!=null?'data-panel="mind" data-episode="'+r.episode+'" data-tic="'+r.tic+'" title="追溯这段经历"':'data-jump="'+r.i+'"';
  return '<button class="entry '+(r.i===i?'on':'')+'" data-index="'+r.i+'" '+jump+'><time title="'+time(r.tic)+'">T '+r.tic+'</time><span style="color:'+lanes[r.type][1]+'">'+lanes[r.type][0]+'</span><span>'+esc(r.text)+'</span></button>';
 }).join(''):'<p class="hint">没有匹配的事件</p>')+
 (start+chunk.length<filtered.length?more('后续 '+(filtered.length-start-chunk.length)+' 条',Math.min(filtered.length-1,start+275)):'');
}

