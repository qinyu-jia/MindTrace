const $=id=>document.getElementById(id);
const all=sel=>Array.from(document.querySelectorAll(sel));
function pressed(list,check){for(const b of list)b.setAttribute('aria-pressed',check(b))}
function buttons(id,items,onSelect){
 for(const [key,label] of Object.entries(items)){
  const b=document.createElement('button'); b.textContent=label;
  b.onclick=()=>{pressed(all('#'+id+' button'),x=>x===b);onSelect(key)};
  $(id).append(b);
 }
 $(id).firstChild.click();
}
for(const b of all('.rail button')) b.onclick=()=>{
 pressed(all('.rail button'),x=>x===b);
 $('still').src=window.stills?.[b.dataset.t]||'logic-v3/'+b.dataset.t+'.jpg';
 $('time').textContent='T'+b.dataset.t;
};
const nodeInfo=[
 ['感知','谁知道这件事？','第 1289 刻，机枪进入灯塔的视野。受击方向可以知道，开枪者若不在视野中，身份就可能缺失。事后不能把匿名伤害归给最近的人。'],
 ['注意与记忆','看见之后，什么会留下？','注意力决定优先处理的线索。近期事件进入有限槽位，独立重遇可以沉淀成人物经验。换一场比赛，对人的印象能跟过去，旧地图里的补给坐标会失效。'],
 ['候选与代价','没有额外偏好，也可以行动','从眼前和记忆中的机会生成候选。武器需求、耗时、暴露与切换都会参与计算。角色可以边移动边射击，也可以在接近途中经过补给。'],
 ['具体意图','长期偏好遇到具体对象','灯塔重生后再次获得霰弹枪，随后看见了机枪。此时他对「变化」的偏好参与形成了一项具体意图，目标是眼前这把机枪。意图给相关候选加分。'],
 ['选择','第 1323 刻，哪条路更值得？','机枪带来的补给和注意得分共 31.2，耗时与切换扣去 25.2153。意图再加 2.2123，得到 8.1970。另一项探索得分 8.1858。'],
 ['身体','选择如何落到动作？','原赛提交的侧移指令为 −7，转向约 −1.749°。撤销第 489 刻的增长后，两项分别为 0 和约 0.001°。身体还会根据瞄准偏差等条件拦截开火。'],
 ['经历与欲望','上一刻的结果，下一刻的偏好','收到实际反馈，再回查之前提交过的行动。第 489 刻，装备净增与 60 刻的投入相符。评价会改变欲望，之后遇到新刺激时，新的偏好才会参与选择。']
];
buttons('nodes',nodeInfo.map(x=>x[0]),k=>{
 const [,h,p]=nodeInfo[k];$('explain').innerHTML='<h3>'+h+'</h3><p>'+p+'</p>';
});
$('nodes').insertAdjacentHTML('afterbegin','<svg aria-hidden="true" viewBox="0 0 1000 144" preserveAspectRatio="none"><path d="M72 72H241 C333 72 302 32 410 32 S499 72 590 72 H928 M241 72 C333 72 302 112 410 112 S499 72 590 72"/><path class="feedback" d="M928 72 V129 Q928 142 910 142 H430 Q410 142 410 124"/><path class="tips" d="M160 67l6 5-6 5 M500 67l6 5-6 5 M670 67l6 5-6 5 M839 67l6 5-6 5"/></svg>');
let removed=0;
buttons('trials',Object.fromEntries(Object.keys(data.scores).map(n=>[n,n==='0'?'原赛':'撤销 T'+n])),n=>{
 removed=Number(n);
 const [gun,search]=data.scores[n],win=gun>search;
 $('trial').textContent=(removed?'撤销 T'+n+' 后复算':'原赛')+'　/　T1323';
 const lines=all('.verdict path'),words=all('.verdict text');
 [gun,search].forEach((score,j)=>{
  words[2+j].textContent=score.toFixed(6);
  for(const el of [lines[j],words[j],words[j+2]])el.classList.toggle('on',win===(j===0));
 });
 $('winner').textContent=(win?'获取机枪':'继续探索')+'，领先 '+Math.abs(gun-search).toFixed(6)+' 分';
 $('undo').textContent=removed?'恢复原赛　↶':'撤销这一次增长　↗';
});
$('undo').onclick=()=>$('trials').children[Object.keys(data.scores).indexOf(removed?'0':'489')].click();
const e=data.engage;
$('constants').textContent='本段 P = '+e.P.toFixed(6)+'，F = '+e.F.toFixed(6)+'，C = '+e.C.toFixed(6)+'。更新后限制在 0 到 100 分。';
function evaluate(d){
 const room=1-d,after=Math.max(0,Math.min(1,d+e.rate*(e.P-(e.F+e.C)*room)*room));
 const change=100*(after-d);
 $('out').innerHTML=(100*d).toFixed(4)+' → '+(after*100).toFixed(4)+'<small>'+(d===e.before?'真实记录':'单次复算')+'　'+(change>0?'+':'')+change.toFixed(4)+'</small>';
}
$('prior').oninput=()=>evaluate(+$('prior').value/100);
$('birth').onclick=()=>{$('prior').value=15;evaluate(.15)};
$('actual').onclick=()=>{$('prior').value=e.before*100;evaluate(e.before)};
$('actual').click();

const names=['余烬','回声','游隼','灯塔'],colors=['#c14e29','#1669e0','#00836e','#8143bb'];
const dims=['杀戮','求生','交战','改善'],labels=['杀戮','求生','交战','变化'];
let group,zoom=false,plots=[];
$('legend').innerHTML=names.map((n,i)=>'<span style="--c:'+colors[i]+'">'+n+'</span>').join('');
function sync(){
 const index=+$('round').value-1;
 $('roundLabel').textContent='第 '+(index+1)+' 场';
 for(const {chart,y,series} of plots){
  const x=44+index*442/99;
  chart.querySelector('line').setAttribute('transform','translate('+x+' 0)');
  chart.querySelectorAll('circle').forEach((c,i)=>{c.setAttribute('cx',x);c.setAttribute('cy',y(series[i][index]))});
 }
 $('results').innerHTML='<tr><th>局末</th>'+labels.map(l=>'<th>'+l+'</th>').join('')+'</tr>'+
 names.map((n,i)=>'<tr><td style="color:'+colors[i]+'">'+n+'</td>'+dims.map(d=>'<td>'+group[n][d][index].toFixed(2)+'</td>').join('')+'</tr>').join('');
}
function draw(){
 $('plots').replaceChildren(); plots=[];
 dims.forEach((d,k)=>{
  const series=names.map(n=>group[n][d]),v=series.flat();
  const lo=zoom?Math.max(0,Math.floor(Math.min(...v))-1):0,hi=zoom?Math.min(100,Math.ceil(Math.max(...v))+1):100;
  const y=a=>12+146*(hi-a)/(hi-lo);
  const fig=document.createElement('figure');
  fig.innerHTML='<figcaption>'+labels[k]+'</figcaption><svg viewBox="0 0 500 190" aria-label="'+labels[k]+'局末走势">'+
  [hi,(hi+lo)/2,lo].map(a=>'<text x="35" y="'+(y(a)+5)+'" text-anchor="end">'+a+'</text><path d="M44 '+y(a)+'h442" stroke="#e8edf4"/>').join('')+
  series.map((s,i)=>'<polyline points="'+s.map((a,j)=>(44+j*442/99)+','+y(a)).join(' ')+'" stroke="'+colors[i]+'" stroke-width="2.3" fill="none" stroke-linejoin="round"/>').join('')+
  '<line y1="8" y2="162" stroke="#798da9" stroke-dasharray="3 2"/>'+colors.map(c=>'<circle r="4.5" stroke="white" fill="'+c+'"/>').join('')+
  '<text x="44" y="180">1</text><text x="257" y="180">50</text><text x="462" y="180">100</text></svg>';
  const chart=fig.querySelector('svg');
  function move(ev){
   const r=chart.getBoundingClientRect();
   $('round').value=1+Math.round(((ev.clientX-r.left)*500/r.width-44)*99/442);
   sync();
  }
  chart.onpointerdown=move;
  chart.onpointermove=ev=>{if(ev.buttons===1)move(ev)};
  plots.push({chart,y,series});$('plots').append(fig);
 });sync();
}
$('round').oninput=sync;
$('zoom').onclick=()=>{zoom=!zoom;$('zoom').setAttribute('aria-pressed',zoom);$('zoom').textContent=zoom?'恢复统一纵轴':'放大纵轴';draw()};
buttons('groups',{'v3-15':'V3 · 初值 15','v3-0':'V3 · 初值 0','v2':'修复 V2','v2-legacy':'原 V2'},key=>{
 group=data.curves[key]; draw();
 $('groupnote').textContent=(key.startsWith('v3')?'归因 2 · 两组 V3 百局均无人达到 90。':(key==='v2'?'修复重生时生命基线的 V2。':'早期 V2 存档，重生可能被误认为恢复。')+'第四维沿用当时的「改善」定义。')+' 拖动时间轴或点曲线查看局末值。放大时各图独立缩放。';
});

const desk=$('recording'),marks=all('#marks button'),pending=new Map();
window.hubData??={};
function packet(key){
 if(key==='desk'&&window.hubDesk)return Promise.resolve();
 if(hubData[key])return Promise.resolve(hubData[key]);
 if(!pending.has(key))pending.set(key,new Promise((ok,fail)=>{
  const s=document.createElement('script');s.src='logic-v3/'+key+'.js';
  s.onload=()=>ok(hubData[key]);s.onerror=()=>fail(Error('回放载入失败，请刷新页面重试'));
  document.body.append(s);
 }).finally(()=>pending.delete(key)));
 return pending.get(key);
}
let ready,media,requested=489,initializing=true;
async function mount(){
 await packet('desk');
 const {match,arena,page}=hubDesk;
 media=publicFootage(match.fps,match.frames);
 media.prefetch('P1',(requested-1)/2);
 await packet('P1');
 const initialTic=requested;
 window.hubReplay={
  initial:'p=P1&compare=1&tic='+requested+(requested===489?'&tab=mind&episode=0':'&tab=intent&option=0'),
  frame:media.frame,
  async read(url){
   if(url==='matches')return [match];
   const key=url.split('/').pop();
   if(key==='arena')return arena;
   if(!match.players.some(p=>p.id===key))throw Error('未包含该档案');
   const bytes=Uint8Array.from(atob(await packet(key)),ch=>ch.charCodeAt(0));
   const body=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
   return new Response(body).json();
  },
  position(q){
   $('status').hidden=true;
   pressed(marks,b=>q.get('p')==='P1'&&q.get('tic')===b.dataset.at);
   if(initializing){
    initializing=false;
    if(requested!==initialTic)setTimeout(()=>locate(requested),0);
   }
  }
 };
 desk.srcdoc=page;
}
function start(){if(!ready)ready=mount().catch(err=>{$('status').textContent=err.message;ready=null})}
function locate(tic){
 requested=tic;
 start();
 if(!initializing)hubReplay.locate(tic,tic===489?'mind':'intent',tic===489?0:null);
}
for(const b of marks)b.onclick=()=>locate(+b.dataset.at);
$('openFrame').onclick=()=>locate(+document.querySelector('.rail [aria-pressed=true]').dataset.t);
new IntersectionObserver(([entry])=>{if(entry.isIntersecting)start()},{rootMargin:'550px'}).observe($('desk'));
new IntersectionObserver(([entry])=>{if(!entry.isIntersecting)window.hubReplay?.pause?.()}).observe($('desk'));
document.addEventListener('visibilitychange',()=>{if(document.hidden)window.hubReplay?.pause?.()});
$('expand').onclick=()=>{start();document.body.classList.add('full');$('close').focus()};
$('close').onclick=()=>{document.body.classList.remove('full');$('expand').focus({preventScroll:true})};
window.addEventListener('keydown',ev=>{if(ev.key==='Escape'&&document.body.classList.contains('full'))$('close').click()});
desk.onload=()=>desk.contentDocument?.addEventListener('keydown',ev=>{if(ev.key==='Escape')$('close').click()});
const reduce=matchMedia('(prefers-reduced-motion:reduce)').matches;
const canvas=$('dots'),ctx=canvas.getContext('2d');
let mx=-500,my=-500,raf=0;
function dots(){
 raf=0;
 const w=canvas.clientWidth,h=canvas.clientHeight;
 ctx.clearRect(0,0,w,h);
 for(let i=12;i<w;i+=24)for(let j=10;j<h;j+=24){
  const dx=i-mx,dy=j-my,r=Math.hypot(dx,dy),a=Math.max(0,1-r/170)**2;
  const edge=Math.min(1,Math.abs(i/w-.5)*3.3)*Math.sin(j/h*Math.PI);
  ctx.fillStyle='rgba(56,128,233,'+(edge*.21+a*.55)+')';
  ctx.beginPath();ctx.arc(i+dx*a,j+dy*a,1+2*a,0,7);ctx.fill();
 }
}
if(!reduce){
 document.querySelector('header').onpointermove=ev=>{
  const rect=canvas.getBoundingClientRect();mx=ev.clientX-rect.left;my=ev.clientY-rect.top;
  if(!raf)raf=requestAnimationFrame(dots);
 };
 document.querySelector('header').onpointerleave=()=>{mx=my=-500;dots()};
}
function layout(){
 const dpr=Math.min(devicePixelRatio,2);
 canvas.width=canvas.clientWidth*dpr;canvas.height=canvas.clientHeight*dpr;ctx.scale(dpr,dpr);dots();
 const path=document.querySelector('.word #Trace path:last-child'),point=path.getPointAtLength(path.getTotalLength()).matrixTransform(path.getScreenCTM());
 const bounds=$('ink').getBoundingClientRect(),badge=document.querySelector('.eyebrow b').getBoundingClientRect();
 const x=point.x-bounds.left,y=point.y-bounds.top,X=badge.left+20,Y=badge.top-bounds.top+20,W=bounds.width;
 const side=Math.min(W-10,Math.max(x+34,.91*W));
 $('ink').setAttribute('viewBox','0 0 '+W+' '+bounds.height);
 const bend=Math.min(46,(side-x)*.37);
 $('ink').querySelector('path').setAttribute('d','M'+x+' '+y+' C'+(x+bend)+' '+(y-bend*.6)+' '+side+' '+(y-bend)+' '+side+' '+(y+50)+' C'+side+' '+(Y-13)+' '+(W*.74)+' '+(Y-46)+' '+(W*.52)+' '+(Y-46)+' S'+(X-55)+' '+(Y-54)+' '+X+' '+Y);
}
new ResizeObserver(layout).observe(document.querySelector('main'));
layout();
for(const section of all('section'))new IntersectionObserver(([e])=>{
 if(e.isIntersecting)all('.links a').forEach(a=>a.classList.toggle('active',a.hash==='#'+section.id));
},{rootMargin:'-12% 0px -61%'}).observe(section);
