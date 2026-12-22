// Locally drawn controls, player marks and spatial overlays. All dynamic labels are escaped.
const paths = {
 compare:'M3 4h18v16H3zM12 11h9v9h-9Z',
 share:'M9 9l4-4a4.25 4.25 0 1 1 6 6l-4 4m0 0-4 4a4.25 4.25 0 1 1-6-6l4-4m0 6 6-6',
 rewind:'M4 10h10a6 6 0 0 1 0 12H8M4 10l6-6M4 10l6 6',
 archive: 'M3 6h7l2 2h9v12H3z M3 6V4h7l2 2',
 external: 'M6 18 18 6M7 6h11v11',
 keyboard: 'M2 5h20v14H2z M6 9h.2m3.8 0h.2m3.8 0h.2m3.8 0h.2M6 12h.2m3.8 0h.2m3.8 0h.2m3.8 0h.2M8 15.5h8',
 plus:'M12 4v16M4 12h16', x:'M6 6l12 12M6 18 18 6',
 copy:'M8 8h12v12H8zM4 16V4h12', eye:'M2 12Q12 -3 22 12 12 27 2 12Z M15 12a3 3 0 1 0-6 0 3 3 0 0 0 6 0Z',
 map:'M3 6l6-3 6 3 6-3v15l-6 3-6-3-6 3zM9 3v15M15 6v15',
 prev:'M5 5v14M19 5 9 12 19 19Z',next:'M19 5v14M5 5l10 7-10 7Z',
 play:'M6 4v16l14-8z', pause:'M6 4h4v16H6zM14 4h4v16h-4z',
 full:'M3 9V3h6M15 3h6v6M3 15v6h6M15 21h6v-6',arrow:'M4 12H20M14 6l6 6-6 6',
 chevron:'M6 9l6 6 6-6', pulse:'M2 12h5l3-8 4 16 3-8h5',
 target:'M12 2v4M12 18v4M2 12h4M18 12h4M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0 M11.5 12h1',
 health:'M9 3h6v6h6v6h-6v6H9v-6H3V9h6Z',armor:'M12 3 4 6v5q0 6 8 10 8-4 8-10V6Z',
 ammo:'M6 20V8l2-4 2 4v12Zm8 0V8l2-4 2 4v12ZM6 16h4M14 16h4',
 dice:'M4 4h16v16H4z M8 8h.5m3.5 4h.5m3.5 4h.5',
 pin:'M12 22S4 13 4 10a8 8 0 0 1 16 0q0 3-8 12M10 10a2 2 0 1 0 4 0 2 2 0 0 0-4 0',
 memory:'M3 7l9-4 9 4-9 4zM3 12l9 4 9-4M3 17l9 4 9-4',
 sound:'M4 10v4m4-8v12m4-15v18m4-13v8m4-6v4',
 check:'M4 13l5 5L20 6', tune:'M3 7h4m4 0h10M3 17h10m4 0h4M7 5h4v4H7zM13 15h4v4h-4z'
};
export const icon = key => '<svg class="glyph" viewBox="0 0 24 24" fill="'+ (['play','pause','health'].includes(key)?'currentColor':'none')+'" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="'+ paths[key] +'"/></svg>';
export const $ = id => document.getElementById(id);
export const esc = x => String(x ?? '').replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export const maps = {map01:'铸造庭院',map02:'回声长廊',map03:'北环货运站',map04:'北环 · 转运枢纽'};
export const keys = {persistence:'执念',courage:'胆量',vigilance:'警觉',spacing:'距离感',patience:'耐心'};
export const colors = ['#2064dd','#087f76','#7551ce','#bf464d','#95631c'];
export const hue = id => colors[Number(String(id).slice(1))-1] || '#fff';
export const signed = x=> (x>0?'+':'')+Number(x).toFixed(1);
export function time(tic, frac=true) {
 const t=Math.max(0,Math.round(tic*100/35)), p=x=>String(Math.floor(x)).padStart(2,'0');
 return p(t/6000)+':'+p(t/100%60)+(frac?'.'+p(t%100):'');
}
export function date(iso) {
 const d = new Date(iso), p=x=>String(x).padStart(2,'0');
 if(isNaN(d)) return esc(iso);
 return d.getFullYear()+'.'+p(d.getMonth()+1)+'.'+p(d.getDate())+'　'+p(d.getHours())+':'+p(d.getMinutes());
}

export function badge(id){
 return '<b class="badge" style="--hue:'+hue(id)+'">'+ esc(id) +'</b>';
}

// Perspective is intentionally explicit: only the omniscient map uses precise world coordinates.
export function scaleCanvas(c) {
 const d=Math.min(2,window.devicePixelRatio||1);
 const w=c.clientWidth,h=c.clientHeight;
 if (!w||!h) return null;
 const ctx=c.getContext('2d');
 if (c.width!==Math.round(w*d)) c.width=Math.round(w*d);
 if (c.height!==Math.round(h*d)) c.height=Math.round(h*d);
 ctx.setTransform(d,0,0,d,0,0);
 ctx.clearRect(0,0,w,h);
 return {ctx,w,h};
}
export function mapRenderer(canvas, arena) {
 const xs=[],ys=[];
 for(const [x,y,x2,y2] of arena.walls) {xs.push(x,x2);ys.push(y,y2)}
 for(const [x,y] of arena.points||[]){xs.push(x);ys.push(y)}
 const left=Math.min(...xs),bottom=Math.min(...ys),right=Math.max(...xs),top=Math.max(...ys);
 return function draw(objects,player,trail,subjective=false) {
  const z=scaleCanvas(canvas);
  if(!z) return;
  const {ctx:g,w,h}=z,mini=w<290;
  const r=Math.min((w-(mini?30:64))/(right-left||1),(h-(mini?44:110))/(top-bottom||1));
  const X=x=>(x-(right+left)/2)*r+w/2, Y=y=>((top+bottom)/2-y)*r+h/2-(mini?-7:6);
  g.fillStyle='#f2f6fc';g.fillRect(0,0,w,h);
  g.fillStyle='#ced9e7';
  for(let x=w/2%18;x<w;x+=18)for(let y=h/2%18;y<h;y+=18)g.fillRect(x,y,1,1);
  for(const [x,y,x2,y2] of arena.blocks||[]){
   g.fillStyle=right-left>1600?(x+x2<0?'#ebd9c9':'#cbdff4'):'#dce5f1';
   g.fillRect(X(x),Y(y2),r*(x2-x),r*(y2-y));
  }
  g.lineCap='round';g.strokeStyle='#8e9caf';g.lineWidth=mini?1.4:right-left>1600?2:4;g.beginPath();
  for(const [x,y,x2,y2] of arena.walls){g.moveTo(X(x),Y(y));g.lineTo(X(x2),Y(y2))}
  g.stroke();
  for(const p of objects){
   if(p.dead||p.x==null||p.y==null)continue;
   const isPlayer=!p.kind||p.kind==='enemy',col=isPlayer?hue(p.id):'#34507a';
   const x=X(p.x),y=Y(p.y),a=mini?4:9;
   if(p.id===player.id){
    g.strokeStyle=col+'aa';g.beginPath();g.lineWidth=2;
    for(const t of trail) if(t.life===p.life&&!t.dead)g.lineTo(X(t.x),Y(t.y));
    g.lineTo(x,y);g.stroke();
    g.beginPath();g.arc(x,y,a*1.45,0,Math.PI*2);g.strokeStyle=col;g.stroke();
   }
   g.save();g.translate(x,y);
   if(p.known||!isPlayer){
    if(p.known)g.setLineDash([3,2]);
    g.beginPath();g.arc(0,0,a*.8,0,Math.PI*2);
    g.fillStyle=p.known?'#fff':col;g.fill();g.strokeStyle=col;g.lineWidth=1.5;g.stroke();
   }else{
    g.rotate(-p.yaw*Math.PI/180);
    g.beginPath();g.moveTo(0,0);g.arc(0,0,Math.min(w,h)*.16,-Math.PI/4,Math.PI/4);g.closePath();
    g.fillStyle=col+'25';g.fill();
    g.beginPath();g.moveTo(a,0);g.lineTo(-a*.8,-a*.8);g.lineTo(-a*.3,0);g.lineTo(-a*.8,a*.8);g.closePath();
    g.strokeStyle='#fff';g.lineWidth=1.5;g.stroke();g.fillStyle=col;g.fill();
   }
   g.restore();
   if(mini&&!isPlayer)continue;
   const text=isPlayer?p.id:p.name;
   g.fillStyle=col;g.font=mini?'bold 10px Consolas':'bold 12px Microsoft YaHei UI';
   g.lineWidth=3;g.strokeStyle='#fff';const tx=Math.min(w-g.measureText(text).width-2,x+a);
   g.strokeText(text,tx,y-a);g.fillText(text,tx,y-a);
  }
  g.font=mini?'bold 11px Microsoft YaHei UI':'13px Microsoft YaHei UI';g.fillStyle='#253f68';
  g.fillText(subjective?(mini?'认知 · 虚线为记忆':'认知地图 · 虚线为最后已知位置'):'观战 · 全员位置',mini?7:14,mini?15:24);
 };
}

// Unknown and remembered positions must be derived without looking at world or truth.
export function knownObjects({self,visible,brain}){
 const seen=new Set(visible.map(v=>v.id));
 const remembered=brain.memory.filter(v=>!seen.has(v.id)&&
  ['enemy','medkit','ammo','weapon','armor'].includes(v.kind)&&v.confidence>0);
 return [...remembered.map(p=>({...p,known:true})),...visible,self];
}
