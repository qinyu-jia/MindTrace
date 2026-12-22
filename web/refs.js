// The locator travels with each source, including its seat in the archived match.
import {esc,icon} from './graphics.js';

export function locator(ref){
 const kind=ref.kind||ref.label?.match(/杀戮|求生|交战|改善/)?.[0];
 const phase=ref.phase||(/欲望/.test(ref.label)?'欲望':/意图/.test(ref.label)?'意图':null);
 if(ref.episode!=null)return 'data-episode="'+Number(ref.episode)+'" ';
 if(ref.section)return 'data-section="'+esc(ref.section)+'" ';
 if(ref.event!=null&&!phase)return 'data-event="'+Number(ref.event)+'" ';
 return (ref.id&&phase!=='欲望'?'data-object="'+esc(ref.id)+'" ':'')+
  (kind?'data-kind="'+esc(kind)+'" ':'')+(phase?'data-phase="'+esc(phase)+'" ':'');
}
export function link(text,panel,tic,id='',ref={}){
 return '<button class="stepLink" data-panel="'+panel+'" '+
  locator(panel==='memory'?{...ref,event:null}:ref)+
  (tic!=null||ref.tic!=null?'data-tic="'+esc(tic??ref.tic)+'" ':'')+(id?'data-find="'+esc(id)+'" ':'')+
  (ref.match?'data-match="'+esc(ref.match)+'" ':'')+(ref.player?'data-person="'+esc(ref.player)+'" ':'')+
  (ref.life?'data-life="'+Number(ref.life)+'" ':'')+(ref.uid?'data-uid="'+esc(ref.uid)+'" ':'')+'>'+esc(text)+(tic!=null?' <b>T '+esc(tic)+'</b>':icon('arrow'))+'</button>';
}
export function sourceLink(v,f,panel){
 const name=v.label||'来源';
 const prev=v.match&&v.match!==f.origin?.match;
 panel??=/意图|欲望/.test(name)?'mind':name==='上次决定'?'intent':/危险|记忆/.test(name)?'memory':'sense';
 const suffix=v.id&&/^P[1-5]$/.test(v.id)&&!prev?' '+v.id:'';
 if(v.episode!=null)panel='mind';
 else if(v.event!=null&&panel==='mind')panel='sense';
 if(v.episode==null&&v.match===f.origin?.match&&v.tic===f.tic&&panel==='mind')
  return '<button class="stepLink" data-journal '+locator(v)+'>'+esc(name+suffix)+' · 本帧</button>';
 return link((prev?'跨局 · 视角 '+v.player+'　':'')+name+suffix,panel,v.tic,'',v);
}
