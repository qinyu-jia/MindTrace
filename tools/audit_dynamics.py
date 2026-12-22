"""Synthetic stress tests for candidate preference laws. No game or match imports."""
import csv
from itertools import product
from math import log1p
from pathlib import Path
from random import Random
from statistics import mean, pstdev

OUT = Path(__file__).resolve().parents[1] / "experiments" / "v3-dynamics"
LAWS = {
    "linear": ("净体验", "P − C"),
    "resist": ("热爱抵抗", "P − C(1−D)"),
    "soft": ("抵抗 × 软边界", "[P − C(1−D)] D(1−D)"),
    "balance": ("双向余量", "P(1−D) − CD"),
}
SUCCESS = (.7, .1)
FAIL = (.2, .6)
CRUSH = (0., 1.)
EMPTY = (0., 0.)
SEED = 175
LENGTH = 400


def update(d, experience, law, rate=.02, strict=False):
    """Strict eligibility assumes no residual intent can act at zero."""
    p, c = experience
    if strict and d == 0:
        return 0.
    if law == "linear":
        s = p-c
    elif law == "resist":
        s = p-c*(1-d)
    elif law == "soft":
        s = (p-c*(1-d))*d*(1-d)
    elif law == "balance":
        s = p*(1-d)-c*d
    else:
        raise ValueError(law)
    return min(1., max(0., d + rate*s))


def simulate(start, experiences, law, rate=.02, strict=False):
    values = [start]
    for e in experiences:
        values.append(update(values[-1], e, law, rate, strict))
    return values


def cases():
    n = LENGTH
    return {
        "无经历": [EMPTY]*n,
        "连续成功": [SUCCESS]*n,
        "连续受挫": [FAIL]*n,
        "纯损失": [CRUSH]*n,
        "先胜后惨败": [SUCCESS]*(n//2)+[CRUSH]*(n//2),
        "先惨败后胜": [CRUSH]*(n//2)+[SUCCESS]*(n//2),
        "胜负交替": [SUCCESS, FAIL]*(n//2),
        "等量正负": [(.4,.4)]*n,
        "临界输入": [(.34,.4)]*n,
        "相同经历不同顺序": Random(SEED).sample([SUCCESS,FAIL]*(n//2),n),
    }


def save(name, rows):
    if not rows:
        raise ValueError(f"No results for {name}")
    with (OUT/name).open("w",encoding="utf-8-sig",newline="") as fp:
        w = csv.DictWriter(fp,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def stresses():
    result = []
    for law, (case,seq), start, rate, strict in product(
            LAWS, cases().items(), (0., .149, .15, .151, .5, .9, .99, 1.),
            (.005,.02,.08), (False, True)):
        v = simulate(start,seq,law,rate,strict)
        result.append(dict(law=law,case=case,start=start,rate=rate,strict=int(strict),
                           **{f"d{i}":v[i] for i in (1,17,100,200,300,400)},
                           first_zero=next((i for i,x in enumerate(v) if x==0),None),
                           first_one=next((i for i,x in enumerate(v) if x==1),None),
                           clipped_share=sum(x in (0,1) for x in v[1:])/LENGTH))
    return result


def populations():
    # Identical input streams across laws, independent streams across dimensions.
    # Each individual sees the exact same multiset, only permutations differ.
    result = []
    for law,rate in product(LAWS,(.005,.02,.08)):
        rng = Random(SEED)
        for person in range(128):
            final = []
            for axis in range(4):
                seq = [(.7,.1),(.1,.7)]*(LENGTH//2)
                rng.shuffle(seq)
                final.append(simulate(.15,seq,law,rate)[-1])
            result.append(dict(law=law,rate=rate,person=person,
                               **{f"axis{i}":x for i,x in enumerate(final)},
                               high=int(min(final)>=.9),low=int(max(final)<=.1)))
    return result


def horizons():
    """Separate a true endpoint from rounding 99.99% to 100% on display."""
    rows = []
    for law,rate,start in product(LAWS,(.005,.02,.08),(0.,.15,.99,1.)):
        v = simulate(start,[(.4,.4)]*4000,law,rate)
        for t in (17,400,4000):
            after = simulate(v[t], [CRUSH]*200, law, rate)[-1]
            rows.append(dict(law=law,rate=rate,start=start,steps=t,value=v[t],
                             exact_one=int(v[t]==1),after_200_losses=after))
    return rows


def pulse_test():
    """Synthetic unit relevance, no decay. The log is applied at only one stage."""
    rows = []
    for drive,k,n in product((0.,.15,.5,.9,1.),(0,3,9),(1,3,10)):
        def curve(x):
            return log1p(k*x)/log1p(k) if k else x
        base = 1-(1-drive)**n
        rows.append(dict(drive=drive,k=k,pulses=n,linear=base,
                         log_stimulus=1-(1-curve(drive))**n,
                         log_value=curve(base)))
    return rows


def draw(law, case, starts):
    colors = ("#1863dc","#b05e08","#00816e","#9749b0")
    paths = []
    for start,color in zip(starts,colors):
        values = simulate(start, cases()[case],law)
        points = " ".join(f"{i},{110-100*x:.3f}" for i,x in enumerate(values))
        paths.append(f'<polyline points="{points}" stroke="{color}"><title>初值 {start:.1%} · 末值 {values[-1]:.3%}</title></polyline>')
    return ('<svg viewBox="-4 0 408 120" fill="none" stroke-width="2">'
            '<path d="M0 10H400 M0 60H400 M0 110H400 M200 10V110" stroke="#e1e6ef" stroke-width="1"/>'
            + "".join(paths) + "</svg>")


def report(pop):
    yield """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>MindTrace · 欲望动力学</title>
<style>body{max-width:1080px;margin:auto;padding:4vw;font:16px/1.75 system-ui;color:#1b2a40}
h1{font-size:clamp(30px,5vw,55px);letter-spacing:-.04em;margin:12px 0}h2{margin:48px 0 8px}
p{max-width:780px}small,a{color:#1863dc}section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,370px),1fr));gap:16px 36px}
article{border-top:1px solid #dde3eb;padding:14px 0}svg{display:block;width:100%;margin-top:8px}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}td,th{padding:9px;text-align:right;border-bottom:1px solid #e5e9ef}td:first-child,th:first-child{text-align:left}
div{overflow:auto}span{white-space:nowrap}footer{margin:40px 0}</style>
<small>MINDTRACE &nbsp; / &nbsp; V3 &nbsp; · &nbsp; 03 &nbsp; 动力学压力测试</small>
<h1>同样的失败，会留下什么？</h1>
<p>合成实验。横轴为 0 到 400 次评价，纵轴为 0 到 100% 的欲望。细竖线标记第 200 次。这里的输入由研究者指定，不能据此解释任何真实选手。</p>
<p>每步将 D 加上 0.02 × 下列公式，越界截断。P 表示正面体验，C 表示挫败和代价。允许基础行动唤起欲望。四条规则都从相同输入出发。</p>"""
    for case, starts, desc in (
        ("连续受挫",(.15,.5,.9),"每次仍有 0.2 的正面体验，代价为 0.6。热爱抵抗模型的分界点是 2/3。"),
        ("先胜后惨败",(.15,), "前半段 P=0.7、C=0.1，后半段 P=0、C=1。看清哪一种热爱在变化发生之前就触顶。"),
        ("临界输入",(.149,.15,.151),"每次 P=0.34、C=0.4。三条线只差千分之一。临界点专门选在 15%，用于暴露敏感性。"),
        ("等量正负",(.15,.5,.9),"每次 P=C=0.4。等量输入只对净体验规则中性。其他规则可能自发产生方向。")):
        yield f"<h2>{case}</h2><p>{desc}</p>"
        yield "　".join(f'<span style="color:{color}">● 起点 {x:.1%}</span>' for x,color in zip(starts,("#1863dc","#b05e08","#00816e")))
        yield "<section>"
        for key,(name,formula) in LAWS.items():
            yield f"<article><b>{name}</b>　{formula}"+draw(key,case,starts)+"</article>"
        yield "</section>"
    yield """<h2>只改变经历的顺序</h2><p>128 个合成个体，每人四维独立排列，每维各 200 次 (0.7, 0.1) 与 200 次 (0.1, 0.7)，初值 15%。统计 512 个末值的均值和总体标准差，最后两列按人统计。所有规则共享随机序列，种子 175。</p>
<div><table><tr><th>规则</th><th>步长</th><th>均值</th><th>标准差</th><th>四维均 ≥90%</th><th>四维均 ≤10%</th></tr>"""
    for law,rate in product(LAWS,(.005,.02,.08)):
        rows = [r for r in pop if r["law"]==law and r["rate"]==rate]
        vals = [r[f"axis{i}"] for r in rows for i in range(4)]
        yield f'<tr><td>{LAWS[law][0]}</td><td>{rate}</td><td>{mean(vals):.2%}</td><td>{pstdev(vals):.2%}</td><td>{sum(r["high"] for r in rows)}/128</td><td>{sum(r["low"] for r in rows)}/128</td></tr>'
    yield """</table></div><h2>如何解读</h2><p>抵抗会折减负面体验。正负输入总量相同，也能产生净正反馈。软边界降低了实际步长，不能仅凭短时曲线更平稳就认为它解决了通胀。双向余量会把相同恒定输入拉向相同的比例。</p>
<p>这些模型不模拟注意、追求机会或世界反馈。严格意图门槛下，零欲望且无遗留意图不能启动；允许基础经历唤起时，软边界仍会锁住零。详见明细。</p>
<footer><a href="stress.csv">全部条件</a>　<a href="population.csv">个体末值</a>　<a href="horizons.csv">长期与反转</a>　<a href="pulses.csv">对数刺激</a>　<a href="README.md">审计说明</a></footer></html>"""


if __name__ == "__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    pop = populations()
    save("stress.csv", stresses())
    save("population.csv",pop)
    save("horizons.csv",horizons())
    save("pulses.csv",pulse_test())
    (OUT/"index.html").write_text("\n".join(report(pop)),encoding="utf-8")
