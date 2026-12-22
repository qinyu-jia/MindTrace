// Recorded, private experiences only. No observer rows, simulated rewards or interpolated updates.
import {esc,colors} from './graphics.js';
import {link,sourceLink} from './refs.js';

export const driveName=k=>k==='改善'?'变化':k;
const points=v=>(v*100).toFixed(3);
const delta=v=>v===0?'持平':(v>0?'+':'−')+(Math.abs(v)<.000005?'＜0.001':points(Math.abs(v)));
const tint=v=>v>0?'up':v<0?'down':'neutral';
const qty=x=>x==null?'未知':x===true?'是':x===false?'否':esc(x);

export function episodeTitle(e) {
 return [driveName(e.kind),e.target,e.outcome,e.R==null?'暂缓':delta(e.after-e.before),e.reason]
  .filter(Boolean).join(' · ');
}

// Keep the exact frame and array index, as several settlements can share a tic.
export function growthIndex(frames){
 const groups=new Map();
 for(const [i,f] of frames.entries())for(const [episode,e] of (f.brain.episodes||[]).entries()){
  if(!groups.has(e.kind))groups.set(e.kind,[]);
  groups.get(e.kind).push({i,episode,e,tic:f.tic});
 }
 return groups;
}

function graph(steps,index,now){
 const initial=steps[0]?.e.before??now;
 const values=[initial,...steps.map(r=>r.e.after)];
 const low=Math.min(...values),high=Math.max(...values);
 const span=Math.max(.001,high-low);
 const x=i=>(2+i*146/(index||1)).toFixed(2);
 const y=v=>(19+30*((low+high)/2-v)/span).toFixed(2);
 let path='M2 '+y(initial),dots='';
 for(const {i,e,tic,episode} of steps){
  path+='H'+x(i)+'V'+y(e.after);
  dots+='<circle cx="'+x(i)+'" cy="'+y(e.after)+'" r="2.4" data-mark="'+episode+'" data-sample="'+tic+
   '" fill="'+(e.R==null?'white':'currentColor')+'" stroke="currentColor"><title>T '+tic+' · '+esc(episodeTitle(e))+'</title></circle>';
 }
 return '<svg viewBox="0 0 150 38" preserveAspectRatio="none" aria-hidden="true">'+
  '<path d="'+path+'H148" fill="none" stroke="currentColor" stroke-width="1.6"/>'+dots+'</svg>'+
  '<small>局内 '+delta(now-initial)+'　·　'+steps.length+' 段</small>';
}

// Clicking a marker (or its nearest horizontal neighbour) selects one experience.
// Ties, including multiple updates at the same tic, favour the last record.
export function nearestEpisode(ui,kind,fraction){
 const aim=ui.index*fraction;
 let best;
 for(const r of ui.evidence.growth.get(kind)||[]){
  if(r.i>ui.index)break;
  if(!best||Math.abs(r.i-aim)<=Math.abs(best.i-aim))best=r;
 }
 return best;
}

export function growthCharts(ui){
 const {index,frames,evidence}=ui,f=frames[index],b=f.brain;
 const previous=[];
 let s='<h3>四种欲望 <small>百分制</small><button class="link" data-filter="growth" data-find="">全场经历</button></h3>';
 s+='<div class="drives growth">'+Object.entries(b.drives).map(([kind,v],j)=>{
  const name=driveName(kind),src=b.drive_sources?.[kind];
  const steps=(evidence.growth.get(kind)||[]).filter(r=>r.i<=index);
  if(src?.match&&src.match!==f.origin?.match)previous.push(sourceLink({...src,label:name+' · 继承'},f,'mind'));
  const action=steps.length?'data-curve="'+esc(kind)+'"':'data-find="'+esc(name)+'" data-filter="growth"';
  return '<button '+action+' style="color:'+colors[j]+'" title="'+esc(name)+(steps.length?' · 点击标记查看经历':' · 查找全场经历')+'">'+
    '<strong>'+esc(name)+'</strong><b>'+points(v)+'</b>'+graph(steps,index,v)+'</button>';
 }).join('')+'</div><p class="hint">从开局到此刻，纵轴分别放大。点标记追溯经历，空心表示暂缓。</p>';
 if(previous.length)s+='<div class="steps">'+previous.join('')+'</div>';
 return s;
}

function evidenceRows(e,f){
 const unique=new Map();
 for(const r of [{...e.start,label:'起点'},...(e.refs||[]),{...e.end,label:'终点'}]){
  if(r.tic==null)continue;
  const phase=/欲望/.test(r.label)?'欲望':/意图/.test(r.label)?'意图':'';
  const key=[r.match,r.player,r.life,r.tic,r.event,r.episode,phase,r.id].join('/');
  const entry=unique.get(key)||{ref:r,names:[],phase};
  if(r.label&&!entry.names.includes(r.label))entry.names.push(r.label);
  unique.set(key,entry);
 }
 return [...unique.values()].map(({ref:r,names,phase})=>{
  const prev=r.match&&r.match!==f.origin?.match;
  const where=(prev?'跨局 · '+esc(r.player)+' / ':'')+
   (r.event_tic!=null?'事件 T '+esc(r.event_tic)+' → 采样 ':'')+'T '+esc(r.tic);
  const direct={match:r.match,player:r.player,life:r.life,uid:r.uid};
  const go=(text,panel,ref=direct)=>link(text,panel,null,'',{...ref,tic:r.tic});
  let links;
  if(phase==='意图')links=go('意图记录','mind',{...direct,id:r.id,kind:r.kind||e.kind,phase});
  else if(phase==='欲望')links=go(r.episode!=null?'追溯经历':'欲望记录','mind',{...direct,episode:r.episode,phase});
  else if(r.event!=null)links=go('原始事件 '+(r.event+1),'sense',{...direct,event:r.event});
  else {
   links=go('感知','sense');
   if(names.some(n=>/起点|提交|行动/.test(n)))links+=go('选择与替代','intent',{...direct,section:'options'})+go('身体指令','intent',{...direct,section:'body'});
  }
  return '<div class="witness"><small>'+where+'　'+esc(names.join(' · '))+'</small><div class="steps">'+links+'</div></div>';
 }).join('')||'<p class="hint">这段经历未记录可跳转的来源。</p>';
}

function rewardRule(e){
 if(e.R==null)return '本段暂缓评价，净评价记为 0。';
 if(e.kind==='杀戮'){
  const formula=e.evidence?.['亲手完成']==='是'?'1 − 0.5 × (1 − p)²':'0.8 × p²';
  return '进展 p 取个人有效贡献除以 100 HP，最高为 1。R = '+formula+'。';
 }
 if(e.kind==='交战')return '按实际消耗弹药的开火次数 n 计算。R = 1 − 0.5<sup>n / 2</sup>。';
 if(e.outcome==='受挫')return '末次投入后 6 刻内本人阵亡，本段回报记为 0。';
 if(e.kind==='求生')return e.outcome==='暂时脱离'?'暂时脱离的回报记为 0.8。':'回报取生命净增除以 25 HP，最高为 1。';
 if(e.kind==='改善')return '回报取最大一项。新增可用武器为 1，恢复可用为 0.6，弹药池净增除以 40 且最高 0.3，护甲净增除以 100 且最高 0.7。';
 return '';
}

function evaluation(e,key){
 const metrics={R:'回报',E:'努力',I:'参与',C:'代价',F:'挫败',P:'正向评价',score:'净评价',rate:'更新率',before:'更新前',raw:'截断前',after:'更新后',clipped:'发生截断',stalled:'精度停滞'};
 const pairs=entries=>entries.map(([k,v])=>'<div class="pair"><span>'+esc(k)+'</span><div>'+qty(v)+'</div></div>').join('');
 const facts=Object.entries(e.evidence||{});
 const standard=['square-product/1','square-product/2','square-product/3'].includes(e.policy);
 let rule='';
 if(standard){
  const cost=e.policy==='square-product/1'?'同期净损失':'分摊损失';
  rule='<div class="calculation">'+(e.policy!=='square-product/1'?'<p>'+rewardRule(e)+'</p>':'')+
    '<p>努力 E = 1 − 0.5<sup>投入刻数 / 18</sup>。参与 I 按投入时长平均意图支持强度。</p>'+
    '<p>代价取'+cost+'除以 100 HP，最高为 1。</p>'+
    (e.R==null?'':
     '<p>P = 0.4 × R × (0.2 + E) × (1 + 0.5 × I)<br>F = I × E × (1 − R)</p>'+
     '<p>余量 = 1 − 更新前欲望<br>净评价 = (P − (F + C) × 余量) × 余量<br>截断前 = 更新前欲望 + 更新率 × 净评价</p>')+'</div>';
 }
 return '<details data-key="'+esc(key)+'"><summary>证据与评价原值 · '+esc(e.policy)+'</summary>'+
  (facts.length?'<div class="facts"><b>记录与推断</b>'+pairs(facts)+'</div>':'')+
  '<p class="hint">欲望原值为 0 到 1，净评价为模型计算值。</p>'+rule+
  pairs(Object.entries(metrics).map(([k,label])=>[label+' '+k,e[k]]))+'</details>';
}

function observations(e){
 const facts=e.evidence||{};
 const columns=[['投入（刻）','投入','刻'],['实际消耗弹药开火（次）','实发','次'],
  ['个人有效贡献（HP）','贡献','HP'],['生命净增（HP）','净增','HP'],['分摊损失（HP）','分摊','HP']];
 const row=columns.filter(([k])=>k in facts).map(([k,label,unit])=>{
  const x=facts[k];
  return label+' '+(typeof x==='number'?+x.toFixed(2)+' '+unit:qty(x));
 });
 return row.length?'<p>'+row.join('　·　')+'</p>':'';
}

function measures(e){
 const keys={R:'回报',E:'努力',I:'参与',C:'代价'};
 return '<div class="measures">'+Object.entries(keys).map(([k,label])=>{
  const value=e[k];
  const readable=value==null?'未知':value&&Math.abs(value)<.0005?'＜0.001':Number(value).toFixed(3);
  return '<span title="'+k+' = '+qty(value)+'">'+label+'<b>'+readable+'</b></span>';
 }).join('')+'</div>';
}

function compareSamples(e,f,previous){
 if(e.reason!=='自身状态净增'||!previous||previous.self.life!==f.self.life)return '';
 const sample=(text,frame)=>link(text,'sense',frame.tic,'',{section:'status',life:frame.self.life});
 return '<div class="witness"><small>相邻采样 · 核对自身净差</small><div class="steps">'+
  sample('变化前',previous)+sample('变化后',f)+'</div></div>';
}

// These warnings describe limitations of the archived attribution rule.
// They do not recompute an older record using a newer model.
function limits(e){
 const notes=[...(e.gaps||[])];
 if(!notes.length&&e.R==null)notes.push('未记录可结算的回报，本段保持原值。');
 if(e.policy==='square-product/2'){
  if(e.kind==='杀戮'&&e.evidence?.['亲手完成']==='否'&&e.R!=null)
   notes.push('本版按可证下界评价。若完整进展更高，评价方向也可能改变。');
  if(e.kind==='求生'&&/^P[1-5]$/.test(e.target))
   notes.push('本版只记录撤离开始时的首个对象，途中可能更换对手。');
  if(e.kind==='求生'&&e.evidence?.['补给类别']==='medkit')
   notes.push('本版将医疗包的意图加分记在变化项。求生参与为零也可能有意图支持这次拾取。');
 }
 return notes.map(g=>'<p>'+esc(g)+'</p>').join('');
}

export function growthRecords(f,name,previous){
 const episodes=f.brain.episodes||[];
 if(!episodes.length)return '';
 return '<h3>本帧经历 <small>'+episodes.length+' 段 · T '+esc(f.tic)+'</small></h3>'+
 episodes.map((e,j)=>{
  const change=e.after-e.before;
  const gaps=limits(e);
  return '<article class="episode" data-episode="'+j+'"><div class="result"><strong>'+esc(driveName(e.kind))+
   (e.target?' · '+name(e.target):'')+'</strong><b class="'+tint(change)+'">'+(e.R==null?'暂缓':delta(change))+'</b></div>'+
   '<div class="outcome">'+esc(e.outcome)+' <span>'+points(e.before)+' → '+points(e.after)+'</span></div>'+
   '<p>'+esc(e.reason)+'</p>'+observations(e)+measures(e)+(gaps?'<div class="gaps"><b>证据边界</b>'+gaps+'</div>':'')+
   evaluation(e,f.tic+'-'+j)+'<div class="witnesses">'+compareSamples(e,f,previous)+evidenceRows(e,f)+'</div></article>';
 }).join('');
}
