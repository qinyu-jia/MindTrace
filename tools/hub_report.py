"""Read the committed hub100 ledger. Report by UID, not rotating seat number."""
from pathlib import Path
import csv
import json
from collections import Counter
from mindtrace.career import read
from mindtrace.settings import ROOT, HOME

OUT=ROOT/'experiments'/'hub100'


def build():
    key=read(OUT/'progress.json')['career']
    folder=HOME/'.careers'/key
    games=[read(f) for f in sorted(folder.glob('*.json'))][:100]
    names={p['uid']:p['name'] for p in games[0]['players']}
    rows=[]
    relationships=[]
    counts=Counter()
    verified=0
    for n,m in enumerate(games,1):
        audit=OUT/'verification'/f'{n:03}.json'
        if audit.exists():
            report=read(audit)
            assert m['id']==report['id']
            counts.update(report['counts'])
            verified+=1
        minds=read(HOME/m['id']/'after.json')
        assert set(minds)==set(names)
        for p in m['players']:
            uid=p['uid']
            for person in minds[uid]['people']:
                # Same smoothed exchange ratio as Slot.danger, from recorded counters.
                harm=person['taken']+40*person['losses']
                dealt=person['dealt']+40*person['wins']
                relationships.append(dict(round=n, who=names[uid], other=names[person['uid']],
                    danger=(harm+60)/(harm+dealt+120), count=person['count'],
                    losses=person['losses'],wins=person['wins'],origin=person['origin']))
            row=dict(场次=n,选手=names[uid],席位=p['id'],种子=m['seed'],录像=m['video'],
                     净分=p['frags'],死亡=p['deaths'],伤害=p['damage'],命中=p['hits'],
                     交战距离=p['mean_distance'],进逼比例=p['approach_ratio'],
                     **minds[uid]['drives'],对手记忆=len(minds[uid]['people']),编号=m['id'],uid=uid)
            rows.append(row)
    with (OUT/'rounds.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    page="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>北环百局 · MindTrace</title>
<style>
body{font:16px/1.65 system-ui,sans-serif;color:#202939;background:#f6f9fd;max-width:1050px;margin:4vh auto;padding:0 18px}
section{background:white;border:1px solid #dce6f1;border-radius:18px;padding:22px;margin:20px 0;overflow:auto}
h1,h2{margin:0 0 8px;letter-spacing:-.03em}h1{font-size:36px}h2{font-size:21px}
small,p{color:#58677d}a,b{color:#1565d8}a{text-decoration:none}a:hover{text-decoration:underline}
table{width:100%;border-collapse:collapse;white-space:nowrap;font-variant-numeric:tabular-nums}
th,td{border-bottom:1px solid #edf1f5;text-align:right;padding:8px}th:first-child,td:first-child{text-align:left}
button,select{background:white;border:1px solid #d4deea;border-radius:12px;padding:8px 14px;color:inherit;font:inherit}
button{margin:4px;cursor:pointer}button.on{background:#1768e7;color:white}
svg{width:100%;min-width:600px}#all{max-height:480px;overflow:auto}#all th{position:sticky;top:0;background:white}
</style>
<b>MindTrace　/　MAP 04</b>
<h1>北环百局</h1><p>四位选手，每场 45 秒，轮换席位。保留跨局心智，性格不变，不淘汰。种子从 12101 开始逐场递增。</p>
<section><h2>个人赛 · 累计</h2><div id="scores"></div><small>净分采用引擎 frags，可能扣除自杀。进逼比例为逐场比例的均值。所有场次均按人物身份对齐。</small></section>
<section><h2>每一场结束时，他还想要什么？</h2>
<div id="who"></div><p id="key"></p><div id="plot"></div><p id="read"></p>
<small>纵轴 0–100%，横轴为场次。点击曲线区域跳到对应场次的局末心智。单条生涯无法分离地图、席位、种子和经历的影响。</small>
<h2 style="margin-top:26px" id="relations"></h2><div id="people"></div>
<small>危险评价按角色记住的伤害与胜负计算，并非客观胜率。经历次数仅计当前保留的记忆，形成时间可能晚于初遇。</small></section>
<section><h2>回到现场</h2><p>选择场次与选手。所有场次保留认知地图、观战地图和决策轨迹；每第十场另有第一视角。请先启动本机工作台。</p>
<select id="filter"><option>全场次</option><option>只看录像</option></select><div id="all"></div></section>
<section><h2>复核边界</h2><p>VERIFICATION</p>
<p>第一场同种子重跑，联网席位顺序不同。恢复原顺序后仍在第 7 刻发现世界状态差异。以上展示使用原场记录，无法保证从种子还原未录制的第一视角。</p>
<a href="rounds.csv">下载逐局数据 ↗</a></section>
<script>
const rows=ROWS, names=Object.keys(Object.fromEntries(rows.map(r=>[r.选手,1]))), $=id=>document.getElementById(id);
const relations=RELATIONS;
const kinds=['杀戮','求生','交战','改善'], colors=['#cc4957','#09876c','#1468e5','#9251ba'];
const group=name=>rows.filter(r=>r.选手===name),sum=(r,k)=>r.reduce((s,a)=>s+a[k],0);
const table=(heads,a)=>'<table><tr>'+heads.map(t=>'<th>'+t+'</th>').join('')+'</tr>'+a.map(line=>'<tr>'+line.map(t=>'<td>'+t+'</td>').join('')+'</tr>').join('')+'</table>';
const url=(r,end=false)=>'http://127.0.0.1:8765/?match='+r.编号+'&p='+r.席位+'&tic='+(end?1575:1)+'&tab='+(end?'mind':'intent')+'&view='+(r.录像?'pov':'mind');
$('scores').innerHTML=table(['选手','净分','死亡','伤害','进逼比例','首场','最新一场'],names.map(name=>{let a=group(name);return [name,sum(a,'净分'),sum(a,'死亡'),sum(a,'伤害'),(sum(a,'进逼比例')*100/a.length).toFixed(1)+'%',... [a[0],a.at(-1)].map(r=>'<a href="'+url(r,true)+'">第 '+r.场次+' 场 ↗</a>')]}));
$('key').innerHTML=kinds.map((k,i)=>'<span style="color:'+colors[i]+'">● '+k+'</span>').join('　　 ');
function show(name){
 const a=group(name);
 $('relations').textContent='第 '+a.length+' 场结束时，'+name+'眼中的对手';
 const people=relations.filter(r=>r.round===a.length&&r.who===name).sort((a,b)=>b.danger-a.danger);
 $('people').innerHTML=table(['对手','危险评价','记忆中的经历','胜 / 负','记忆形成'],people.map(r=>{
   const o=r.origin, origin=a.find(v=>v.编号===o?.match);
   const link=origin?'<a href="'+url(origin).replace('tic=1&tab=intent','tic='+o.tic+'&tab=memory')+'">第 '+origin.场次+' 场 T'+o.tic+' ↗</a>':'—';
   return [r.other,(r.danger*100).toFixed(1)+'%',r.count,r.wins+' / '+r.losses,link]
 }));
 for(const b of $('who').children)b.classList.toggle('on',b.textContent===name);
 const x=i=>52+880*i/Math.max(1,a.length-1);
 let chart='<svg viewBox="0 0 950 278">';
 for(let i=0;i<=4;i++)chart+='<text x="3" y="'+(25+55*i)+'" fill="#738096">'+(100-25*i)+'%</text><path d="M52 '+(20+55*i)+'h880" stroke="#e4e9f0"/>';
 a.forEach((r,i)=>{if(!i||r.场次%10===0)chart+='<text text-anchor="middle" x="'+x(i)+'" y="266" fill="#738096">'+r.场次+'</text>'});
 kinds.forEach((k,j)=>chart+='<polyline fill="none" stroke-width="2" stroke="'+colors[j]+'" points="'+a.map((r,i)=>x(i)+','+(240-220*r[k])).join(' ')+'"/>');
 $('plot').innerHTML=chart+'</svg>';
 const svg=$('plot').firstChild;
 function read(e){const box=svg.getBoundingClientRect();let i=e?Math.max(0,Math.min(a.length-1,Math.round(((e.clientX-box.left)/box.width*950-52)*(a.length-1)/880))):a.length-1;
 const r=a[i];$('read').textContent=name+' · 第 '+r.场次+' 场　'+kinds.map(k=>k+' '+(r[k]*100).toFixed(1)+'%').join('　');return r}
 read();svg.onpointermove=read;svg.onclick=e=>location.href=url(read(e),true);
}
for(const name of names){const b=document.createElement('button');b.textContent=name;b.onclick=()=>show(name);$('who').append(b)}
show('回声');
function list(){$('all').innerHTML=table(['场次','种子','类型',...names],group(names[0]).filter(r=>!$('filter').selectedIndex||r.录像).reverse().map(r=>[r.场次,r.种子,r.录像?'录像':'轨迹',...names.map(n=>{const v=group(n)[r.场次-1];return '<a href="'+url(v)+'">'+v.席位+' · '+v.净分+' 分 ↗</a>'})]))}
$('filter').onchange=list;list();
</script></html>"""
    msg=(f"已完成 {len(games)} 场，保存 {sum(m['video'] for m in games)} 场录像。"
         f"以原始观测复算 {verified} 场，共 {counts['frames']:,} 个选手采样帧。"
         f"核验 {counts['cross_refs']:,} 次跨场引用。引擎异常记录 {sum(len(m['anomalies']) for m in games)} 条。")
    page=page.replace('RELATIONS',json.dumps(relationships,ensure_ascii=False))
    (OUT/'index.html').write_text(page.replace('VERIFICATION',msg).replace('ROWS',json.dumps(rows,ensure_ascii=False)),encoding='utf8')
    print(msg)


if __name__=='__main__':
    build()
