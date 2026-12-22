"""Read committed careers only. Run with python -m tools.report_v3 --career ID [...]."""
import argparse
import csv
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import re
from statistics import correlation, fmean, pstdev
from urllib.parse import urlencode

from mindtrace.archive import read_trace, save
from mindtrace.motives import KINDS
from mindtrace.replay import decode_packet, load
from mindtrace.settings import HOME, ROOT


OUT = ROOT / "experiments" / "v3-live" / "report"
LABEL = {k: "变化" if k == "改善" else k for k in KINDS}
CACHE_VERSION = 2


def public_name(m):
    if m.get("model"):
        return m["model"]
    return "v2" if m["config"].get("life_baseline") else "v2-legacy"


def history(key, through):
    """Take a consistent prefix, even if the next round is still being played."""
    if not re.fullmatch("[0-9a-f]{16}", key):
        raise ValueError(f"生涯编号无效 {key}")
    slots = sorted((HOME / ".careers" / key).glob("[0-9]*.json"))[:through]
    if not slots:
        raise ValueError(f"没有可汇总的已提交对局 {key}")
    last = None
    for number, slot in enumerate(slots, 1):
        m = load(slot)
        if (m["career"], m["round"], m["previous"]) != (key, number, last):
            raise ValueError(f"生涯记录不连续 {slot}")
        if not m["trace"]:
            raise ValueError(f"缺少私人轨迹 {slot}")
        last = m["id"]
        yield m


def immediate(option, precise):
    # Old, rounded candidates were sorted after rounding. Composite candidates
    # are sorted at full precision even if their components were rounded.
    value = sum(v for k, v in option["terms"].items() if not k.startswith("意图·"))
    return value if precise or "via" in option else round(value, 1)


def rerank(options, precise):
    return max(options, key=lambda o: (immediate(o, precise), -o["order"]))


def option_name(o):
    return " ".join(str(o[k]) for k in ("goal", "tactic", "focus", "via") if o.get(k))


def case(row, f, tag, note, tab, index):
    return {k: row[k] for k in ("career", "round", "match", "seat", "uid", "name")} | dict(
        tic=f["tic"], life=f["self"]["life"], tag=tag, note=note, tab=tab, index=index)


def evidence(row, f, examples, precise):
    """Read participant events, including those arriving on a death sample."""
    events = f["events"]
    for i, event in enumerate(events):
        kind = event["type"]
        if kind not in {"hit", "hurt", "kill"}:
            continue
        row[kind] += 1
        row[kind + "_known"] += bool(event.get("source"))
        if kind == "hit" and event.get("effective") is not None and event.get("source"):
            row["hit_effective"] += 1
        if kind == "kill" and event.get("contribution") is not None:
            row["kill_receipt"] += 1
        if kind != "hit" or event.get("source"):
            continue
        kills = [e["source"] for e in events if e["type"] == "kill"
                 and e["tic"] == event["tic"] and e.get("source")]
        if kills:
            row["unnamed_hit_with_kill"] += 1
            tag = "匿名命中与实名击杀同刻"
            note = (f"第 {event['tic']} 刻反馈命中 {event['amount']}，同刻确认击杀 {'、'.join(kills)}。"
                    "单凭时间重合无法认定命中对象。")
            examples.setdefault(tag, case(row, f, tag, note, "sense", i))
    if f["self"]["dead"]:
        return
    row["live"] += 1
    if not f["submitted"]:
        return
    row["submitted"] += 1
    options = f["brain"]["options"]
    if len(options) <= 1:
        return
    row["multi"] += 1
    top, alt = options[0], rerank(options, precise)
    if top is alt:
        return
    row["flip"] += 1
    row["flip_goal"] += alt["goal"] != top["goal"]
    tag = "移除意图分后首选改变"
    if tag not in examples:
        def show(o):
            return f"{option_name(o)} {o['score']:.4f} → {immediate(o, precise):.4f}"
        examples[tag] = case(row, f, tag, f"原首选 {show(top)}。重排首选 {show(alt)}。", "intent", 0)


def episode_row(f, i, ep):
    end = ep["end"]
    previous = next((r for r in ep["refs"] if r["label"] == "上次欲望依据"), {})
    if ep["start"]["tic"] > end["tic"] or end["tic"] != f["tic"]:
        raise ValueError(f"经历时间错误 {end}")
    return dict(tic=f["tic"], life=f["self"]["life"], episode=i, start=ep["start"]["tic"],
                previous_match=previous.get("match"), previous_tic=previous.get("tic"),
                previous_episode=previous.get("episode"), clipped=ep["clipped"], stalled=ep["stalled"],
                evidence=json.dumps(ep["evidence"], ensure_ascii=False, separators=(",", ":")),
                gaps=" / ".join(ep["gaps"]), **{k: ep[k] for k in (
                    "kind", "target", "reason", "outcome", "R", "E", "I", "C", "F", "P",
                    "score", "rate", "before", "after", "raw", "policy")})


def player(m, p, before, after, frames):
    row = dict(career=m["career"], model=public_name(m), round=m["round"], match=m["id"],
               seed=m["seed"], uid=p["uid"], seat=p["id"], name=p["name"],
               **{k: p[k] for k in ("frags", "deaths", "damage", "approach_ratio")},
               frames=0, live=0, submitted=0, multi=0, flip=0, flip_goal=0,
               hit=0, hit_known=0, hit_effective=0, hurt=0, hurt_known=0, kill=0, kill_known=0,
               kill_receipt=0, unnamed_hit_with_kill=0)
    examples, episodes = {}, []
    alive = {k: [] for k in KINDS}
    first = {k: dict(zero=None, high=None, full=None) for k in KINDS}
    previous = before.get("drives", {}).copy()
    initial = previous.copy()
    for f in frames:
        origin = f["origin"]
        if (origin["match"], origin["uid"], origin["player"], origin["tic"], f["tic"]) != (
                m["id"], p["uid"], p["id"], f["tic"], m["first_tic"] + row["frames"] * m["step"]):
            raise ValueError(f"轨迹身份或时间不连续 {origin}")
        row["frames"] += 1
        b = f["brain"]
        evidence(row, f, examples, m["config"].get("precise_scores", False))
        if row["frames"] == 1:
            for entry in b.get("journal", []):
                if entry["phase"] == "欲望" and "before" in entry:
                    initial.setdefault(entry["kind"], entry["before"])
        for i, ep in enumerate(b.get("episodes", [])):
            change = episode_row(f, i, ep)
            k = ep["kind"]
            if previous.setdefault(k, ep["before"]) != ep["before"]:
                raise ValueError(f"经历前值与上次结算不符 {origin} {k}")
            previous[k] = ep["after"]
            initial.setdefault(k, ep["before"])
            episodes.append(change)
            rising = ep["after"] > ep["before"]
            tag = ("欲望升高" if rising else "欲望降低") if ep["after"] != ep["before"] else "证据缺口"
            if tag not in examples and (ep["after"] != ep["before"] or ep["R"] is None):
                note = (f"{LABEL[k]} · {ep['outcome']}。{ep['reason']}。"
                        f"{100*ep['before']:.3f} → {100*ep['after']:.3f}。")
                examples[tag] = case(row, f, tag, note, "mind", i)
        for k, v in b["drives"].items():
            if not 0 <= v <= 1 or ("episodes" in b and previous.setdefault(k, v) != v):
                raise ValueError(f"轨迹欲望与结算冲突 {origin} {k}")
            previous[k] = v
            initial.setdefault(k, v)
            if not f["self"]["dead"]:
                alive[k].append(v)
            for name, reached in (("zero", v == 0), ("high", v >= .9), ("full", v == 1)):
                if reached and first[k][name] is None:
                    first[k][name] = f["tic"]
    if row["frames"] != m["frames"] or previous != after["drives"]:
        raise ValueError(f"帧数或最终快照不符 {m['id']} {p['id']}")
    drives = {k: dict(initial=initial[k], mean=fmean(vals) if vals else None,
                      sd=pstdev(vals) if vals else None, final=previous[k], **first[k])
              for k, vals in alive.items()}
    return dict(row=row, examples=list(examples.values()), episodes=episodes, drives=drives)


def analyze(job):
    m, cache = job
    folder = HOME / m["id"]
    path = cache / (m["id"] + ".json")
    deps = ["before.json", "after.json", *(p["id"] + ".gz" for p in m["players"])]
    stat = [(folder / name).stat() for name in deps]
    stamp = [CACHE_VERSION, m, [[s.st_size, s.st_mtime_ns] for s in stat]]
    if path.exists():
        cached = load(path)
        if cached["stamp"] == stamp:
            return cached["players"]
    before, after = load(folder / "before.json"), load(folder / "after.json")
    rows = [player(m, p, before.get(p["uid"], {}), after[p["uid"]],
                   read_trace(folder / (p["id"] + ".gz"), decode=decode_packet)) for p in m["players"]]
    save(path, dict(stamp=stamp, players=rows))
    return rows


def lag1(sequence):
    """Adjacent rounds of one stable identity only. A constant has no correlation."""
    pairs = [(a["final"], b["final"]) for a, b in zip(sequence, sequence[1:])
             if a["round"] + 1 == b["round"]]
    if pairs:
        x, y = zip(*pairs)
        if len(set(x)) > 1 and len(set(y)) > 1:
            return correlation(x, y)
    return None


def average(values):
    known = [v for v in values if v is not None]
    return fmean(known) if known else None


def transition(episodes):
    """Sign of the evaluated experience, not of a possibly clipped update."""
    last = None
    for e in episodes:
        score = e["score"] if e["R"] is not None else 0
        e["delta"] = e["after"] - e["before"]
        e["reversed"] = bool(score and last and score * last < 0)
        if score:
            last = score


def changes(episodes):
    scored = [e for e in episodes if e["R"] is not None]
    reverse = [e for e in scored if e["reversed"]]
    return dict(episodes=len(episodes), evaluated=len(scored),
                positive=sum(e["score"] > 0 for e in scored),
                negative=sum(e["score"] < 0 for e in scored),
                neutral=sum(e["score"] == 0 for e in scored),
                up=sum(e["delta"] > 0 for e in scored), down=sum(e["delta"] < 0 for e in scored),
                clipped=sum(e["clipped"] for e in scored), stalled=sum(e["stalled"] for e in scored),
                frozen=sum(e["rate"] == 0 for e in scored),
                reverse=len(reverse), responded=sum(e["score"] * e["delta"] > 0 for e in reverse),
                reverse_step=average(abs(e["delta"]) for e in reverse))


def boundary(rows, field):
    return next((f"{row['round']} / {row[field]}" for row in rows if row[field] is not None), None)


def person(drives, episodes):
    last = drives[-1]
    return {k: last[k] for k in ("career", "model", "uid", "name", "kind")} | dict(
        rounds=len(drives), initial=drives[0]["initial"], final=last["final"],
        live_mean=average(d["mean"] for d in drives), live_sd=average(d["sd"] for d in drives),
        end_mean=fmean(d["final"] for d in drives), end_sd=pstdev(d["final"] for d in drives),
        lag1=lag1(drives), first_zero=boundary(drives, "zero"), first_90=boundary(drives, "high"),
        first_100=boundary(drives, "full"), **changes(episodes))


def totals(people, episodes):
    return {k: people[0][k] for k in ("career", "model", "kind")} | dict(
        people=len(people), person_rounds=sum(p["rounds"] for p in people),
        live_mean=average(p["live_mean"] for p in people), end_mean=fmean(p["end_mean"] for p in people),
        final=fmean(p["final"] for p in people), within=fmean(p["end_sd"] for p in people),
        between=pstdev(p["end_mean"] for p in people),
        lag1=average(p["lag1"] for p in people), lag1_n=sum(p["lag1"] is not None for p in people),
        first_90=sum(bool(p["first_90"]) for p in people),
        first_100=sum(bool(p["first_100"]) for p in people), **changes(episodes))


def performance(m):
    n = len(m["players"]) * m["frames"]
    return dict(career=m["career"], model=public_name(m), round=m["round"], match=m["id"],
                map=m["map"], seed=m["seed"], seconds=m["seconds"], video=m["video"], frames=n,
                compute=m["compute"], elapsed=m["elapsed"], ms_per_frame=1000*m["compute"]/n,
                trace_bytes=sum(v for k, v in m["files"].items() if k.endswith(".gz")),
                video_bytes=sum(v for k, v in m["files"].items() if k.endswith(".jpgs")),
                revision=m["revision"], engine=m.get("engine_sha256"), anomalies=json.dumps(
                    m["anomalies"], ensure_ascii=False))


def summarize(results, manifests):
    rows, examples, drives, episodes, people, groups = [], [], [], [], [], []
    by_career = {}
    for players in results:
        for p in players:
            row = p["row"]
            rows.append(row)
            examples.extend(p["examples"])
            archive = by_career.setdefault(row["career"], {})
            archive.setdefault(row["uid"], []).append(p)
    for individuals in by_career.values():
        for k in KINDS:
            selected, all_events = [], []
            for history in individuals.values():
                timeline, events = [], []
                for p in history:
                    info = {key: p["row"][key] for key in (
                        "career", "model", "round", "match", "seat", "name", "uid")}
                    timeline.append(dict(info, kind=k, **p["drives"][k]))
                    events.extend(info | ep for ep in p["episodes"] if ep["kind"] == k)
                transition(events)
                cursor = 0
                for d in timeline:
                    start = cursor
                    while cursor < len(events) and events[cursor]["round"] == d["round"]:
                        cursor += 1
                    current = events[start:cursor]
                    d.update(changes(current))
                    peak = max(current, key=lambda e: abs(e["delta"]), default=None)
                    d["peak_tic"] = peak["tic"] if peak and peak["delta"] else None
                    d["peak_episode"] = peak["episode"] if d["peak_tic"] is not None else None
                selected.append(person(timeline, events))
                drives.extend(timeline)
                all_events.extend(events)
            groups.append(totals(selected, all_events))
            people.extend(selected)
            episodes.extend(all_events)
    return dict(rounds=rows, drives=drives, people=people, groups=groups, episodes=episodes,
                examples=examples, performance=[performance(m) for m in manifests])


def link(item, port):
    extra = {"mind": dict(episode=item["index"]), "intent": dict(option=0, section="options"),
             "sense": dict(event=item["index"])}
    query = urlencode(dict(match=item["match"], p=item["seat"], tic=item["tic"],
                           tab=item["tab"], view="mind", **extra[item["tab"]]))
    return f"http://127.0.0.1:{port}/?{query}"


def export(out, tables, page):
    for name, rows in tables.items():
        path = out / f"{name}.csv"
        tmp = path.with_suffix(".csv.tmp")
        with tmp.open("w", encoding="utf-8-sig", newline="") as fp:
            if rows:
                writer = csv.DictWriter(fp, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
        tmp.replace(path)
    tmp = out / "index.html.tmp"
    tmp.write_text(page, encoding="utf8")
    tmp.replace(out / "index.html")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--career", action="append", required=True, help="生涯编号，可重复")
    parser.add_argument("--through", type=int, help="仅读取各生涯截至该局的已完成记录")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or args.workers <= 0 or (args.through is not None and args.through < 1):
        parser.error("请检查端口、并发数与截止局数")
    manifests = [m for key in dict.fromkeys(args.career) for m in history(key, args.through)]
    cache = args.out / ".cache"
    cache.mkdir(parents=True, exist_ok=True)
    (cache / ".gitignore").write_text("*\n", encoding="ascii")
    with ProcessPoolExecutor(args.workers) as pool:
        jobs = [(m, cache) for m in manifests]
        tables = summarize(pool.map(analyze, jobs), manifests)
    for item in tables["examples"]:
        item["url"] = link(item, args.port)
    export(args.out, tables, page(tables, manifests, args.port))
    print(args.out / "index.html")
    for name, rows in tables.items():
        print(name, len(rows))


def panel(key, manifests, tables):
    """Store small plotting arrays only. Longer evidence tables stay in CSVs."""
    matches = [m for m in manifests if m["career"] == key]
    first, last = matches[0], matches[-1]
    selected = {name: [r for r in rows if r["career"] == key] for name, rows in tables.items()
                if name != "episodes"}
    people = selected["people"]
    plot = []
    for p in first["players"]:
        uid = p["uid"]
        points = []
        for k in KINDS:
            seq = [r for r in selected["drives"] if r["uid"] == uid and r["kind"] == k]
            points.append([[d["final"], d["mean"], d["peak_tic"], d["peak_episode"]] for d in seq])
        plot.append(dict(name=p["name"], uid=uid, points=points))
    samples = {}
    for c in selected["examples"]:
        samples.setdefault(c["tag"], c)
    perf = selected["performance"]
    count = {k: sum(r[k] for r in selected["rounds"]) for k in (
        "frames", "live", "submitted", "multi", "flip", "flip_goal", "hit", "hit_known",
        "hurt", "hurt_known", "hit_effective", "kill", "kill_receipt", "unnamed_hit_with_kill")}
    locations = [[m["id"], {p["uid"]: p["id"] for p in m["players"]}] for m in matches]
    return dict(id=key, model=public_name(first), name=first["career_name"], n=len(matches),
                map=first["map"].upper(), seeds=[first["seed"], last["seed"]], count=count,
                ms=1000*sum(m["compute"] for m in perf)/count["frames"],
                bytes=sum(m["trace_bytes"] for m in perf), video=sum(m["video"] for m in perf),
                anomalies=sum(len(m["anomalies"]) for m in matches), plot=plot, people=people, locations=locations,
                samples=list(samples.values()), groups=selected["groups"])


def page(tables, manifests, port):
    groups = [panel(key, manifests, tables) for key in dict.fromkeys(m["career"] for m in manifests)]
    data = json.dumps(dict(groups=groups, names=list(LABEL.values())), separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    downloads = " ".join(f'<a href="{file}.csv" download>{file}.csv</a>' for file in tables if tables[file])
    return HTML.replace("@port", str(port)).replace("@csv", downloads).replace("@data", data)


HTML = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>MindTrace · 生涯观察</title>
<style>
:root{--blue:#2563db;--ink:#162744;--muted:#536886;--line:#e1e8f0}
*{box-sizing:border-box}body{margin:0;background:#f8fbff;color:var(--ink);font:15px/1.7 system-ui,"Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
main{max-width:1170px;margin:auto;padding:48px 24px 72px}
header,.row,nav,.legend{display:flex;gap:10px 22px;align-items:center;flex-wrap:wrap}
header,.row{justify-content:space-between}h1,h2,p{margin:0}h1{font-size:36px;letter-spacing:-1px}
h2{font-size:20px}p,small{color:var(--muted)}small{font-size:13px}.brand{color:var(--blue);font-weight:650;letter-spacing:.04em}
button,select{cursor:pointer;font:inherit;color:inherit;background:white;border:1px solid var(--line);padding:7px 13px;border-radius:10px;max-width:100%}
button[aria-pressed=true]{background:#eaf2ff;color:#1259ce;border-color:#abcafb}nav{gap:6px}
section{margin-top:26px}article,figure{background:white;border:1px solid var(--line);padding:22px;border-radius:18px;min-width:0}
.grid{display:grid;grid-template-columns:repeat(2,1fr);gap:16px;margin:16px 0}.stats{grid-template-columns:repeat(4,1fr)}
.stats article{padding:17px 18px}.stats strong{display:block;font-size:24px;letter-spacing:-.03em}
figure{margin:0;padding:15px 18px 6px}figcaption{font-weight:650}.legend{font-size:13px}
i{display:inline-block;height:9px;width:9px;border-radius:10px;margin-right:7px}
svg{display:block;width:100%;font:12px system-ui;fill:var(--muted);overflow:visible}
.slider{display:flex;gap:18px;align-items:center}input{flex:1;accent-color:var(--blue);min-width:90px}
output{font-weight:650;color:var(--blue);white-space:nowrap}.scroll{overflow:auto}
table{width:100%;border-collapse:collapse;text-align:right;font-size:14px;margin:10px 0;white-space:nowrap}
th,td{padding:8px 10px;border-bottom:1px solid #eef2f8}th{color:var(--muted);font-weight:500}
tr>:first-child{text-align:left;padding-left:0}tbody tr:hover{background:#f5f9ff}
summary{cursor:pointer;color:var(--blue);margin-top:12px}a{color:var(--blue);text-decoration:none}a:hover{text-decoration:underline}
.cases a{display:block;margin-bottom:5px;font-weight:600}.cases p{margin-top:7px;font-size:14px}
footer{border-top:1px solid var(--line);padding-top:16px;margin-top:32px;font-size:13px;overflow-wrap:anywhere}
footer a{display:inline-block;margin:8px 18px 0 0}.space{margin:10px 0}.muted{color:var(--muted);font-size:13px}
@media(max-width:850px){.stats{grid-template-columns:1fr 1fr}.stats strong{font-size:20px}}
@media(max-width:660px){main{padding:24px 14px}.grid:not(.stats){grid-template-columns:1fr}.grid{gap:10px}.stats article,article{padding:13px}figure{padding:12px 12px 3px}h1{font-size:30px}h2{font-size:18px}.stats strong{font-size:18px}}
</style></head><body><main>
<header><div><div class="brand">MindTrace　/　V3</div><h1>生涯观察</h1></div>
<select id="career" aria-label="选择实跑组"></select></header>
<p id="meta" class="space"></p>
<div class="grid stats" id="stats"></div>
<section><div class="row"><h2>四种欲望</h2><nav><button id="end">局末</button><button id="avg">局内均值</button><button id="zoom" aria-pressed="false">放大纵轴</button></nav></div>
<div class="row space"><p>按稳定身份连接轮换席位。均值只取存活采样，局末取完整的最后一帧。</p><div class="legend" id="legend"></div></div>
<div class="grid" id="charts"></div><article><div class="slider"><output id="pos"></output><input id="cursor" type="range" min="1" aria-label="查看某场数值"></div>
<div id="values" class="scroll"></div><small>点击蓝色数值，回查该人该场该维度变化幅度最大的一次结算。纵轴默认 0–100，放大时各图单独取范围。边界统计使用未舍入的归档值。</small></article></section>
<section><article><h2>同一个人的起伏，和不同人之间的距离</h2>
<div id="dispersion" class="scroll"></div>
<p class="muted">场内、局末先按人等权平均各场，再平均各人。个体内为各人历场局末标准差的平均。个体间为各人历场局末均值的标准差。相关只算同一人相邻场局末的 Pearson 相关，再对可定义者平均。括号为人数。持续上升或下降也会产生高相关。</p>
<details><summary>按人查首次触界与跨局相关</summary><div id="individual" class="scroll"></div>
<p class="muted">首次取到边界只检查轨迹采样值，以「局 / 刻」标记。零出生的第一帧可能就是零。横线表示未到达或无法计算。</p></details></article></section>
<section id="growth"><article><h2>经历如何留下变化</h2><div id="episodes" class="scroll"></div>
<p class="muted">可评估数除以人次得到人均每场结算量。正、负、零按评价分计。反向指同一人同一维度前后两次非零评价异号，响应指欲望朝新评价方向变化。幅度是反向时实际变化绝对值的均值。记录顺序包含同刻多次结算。</p>
<details><summary>边界截断、浮点停滞和固定组</summary><div id="bounds" class="scroll"></div>
<small>截断指更新值超出边界。停滞指非零步长加到原值后丢失精度。固定组学习率设为零。三类均按已评价经历计数。</small></details></article></section>
<section><div class="row"><h2>从原始证据开始</h2><small>请先启动本机工作台 · 端口 @port</small></div>
<p id="audit" class="space"></p>
<div class="grid cases" id="samples"></div>
<p class="muted">每类只展示按场次、席位、刻排序的第一例。重排固定当前候选，去除所有「意图·」直接分，平分时按原生成顺序。候选、注意力和过去的选择仍受历史影响。该结果不推算另一条生涯。</p></section>
<section id="compare"><article><div class="row"><h2>各组实跑对照</h2><select id="metric" aria-label="对照指标">
<option value="end_mean">历场局末均值</option><option value="live_mean">历场场内均值</option><option value="final">最后一场</option>
<option value="between">个体间标准差</option><option value="within">个体内标准差</option></select></div>
<div id="comparison" class="scroll"></div><small>每组单独开局并延续自己的历史。相同种子无法保证相同的遭遇。相邻帧相关，描述性差距不能直接归因于某一条规则。</small></article></section>
<footer><p id="cost"></p><p>CSV 含全部实跑组。欲望与变化量保留 0–1 原值，内部名称「改善」对应变化。旧档缺少分段经历，相关列的 0 表示无此记录。</p>@csv</footer></main>
<script>
const {groups,names}=@data, $=id=>document.getElementById(id), colors=['#2269e3','#00866c','#d37023','#8954d4','#bd4777','#4b6678'];
const num=x=>x.toLocaleString('zh-CN'), fmt=(v,d=2)=>v==null?'—':v.toFixed(d), pct=v=>v==null?'—':fmt(v*100), ratio=(a,b)=>b?pct(a/b)+'%':'—';
let g,mode=0,zoom=false;
function el(parent,tag,txt){const n=document.createElement(tag);n.textContent=txt??'';parent.append(n);return n}
function dot(parent,i){el(parent,'i').style.background=colors[i%colors.length]}
function table(id,head,rows){
 const box=$(id);box.replaceChildren();const t=el(box,'table'),h=el(el(t,'thead'),'tr'),b=el(t,'tbody');
 for(const label of head)el(h,'th',label);
 for(const row of rows){const r=el(b,'tr');for(const x of row)el(r,'td',x??'—')}
}
function charts(){
 $('charts').replaceChildren();$('avg').setAttribute('aria-pressed',mode===1);$('end').setAttribute('aria-pressed',mode===0);
 const n=g.n, X=i=>n===1?257:32+i*448/(n-1);
 for(const [k,label] of names.entries()){
  const values=g.plot.flatMap(p=>p.points[k].map(a=>a[mode])).filter(v=>v!=null);
  const lo=zoom&&values.length?Math.max(0,Math.floor(Math.min(...values)*100)-1):0;
  const hi=zoom&&values.length?Math.min(100,Math.ceil(Math.max(...values)*100)+1):100;
  const Y=v=>12+136*(hi-v*100)/(hi-lo);
  const fig=el($('charts'),'figure');el(fig,'figcaption',label);
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox','0 0 496 179');fig.append(svg);
  function node(tag,a,txt){const v=document.createElementNS(svg.namespaceURI,tag);for(const [key,x] of Object.entries(a))v.setAttribute(key,x);if(txt!=null)v.textContent=txt;svg.append(v);return v}
  for(const t of [0,.25,.50,.75,1]){const y=lo+(hi-lo)*t;node('path',{d:'M32 '+Y(y/100)+'H480',stroke:'#e2e9f1'});node('text',{x:28,y:Y(y/100)+4,'text-anchor':'end','font-size':zoom?10:12},y)}
  for(const i of new Set([0,Math.round((n-1)/2),n-1]))node('text',{x:X(i),y:169,'text-anchor':'middle'},i+1);
  for(const [j,p] of g.plot.entries()){
   const vals=p.points[k], c=colors[j%colors.length];let d='',prev=false;
   for(const [i,pair] of vals.entries()){const v=pair[mode];if(v==null){prev=false;continue}d+=(prev?'L':'M')+X(i)+' '+Y(v);prev=true}
   node('path',{d,stroke:c,'stroke-width':2,'stroke-linejoin':'round',fill:'none'});
  }
  const s=+$('cursor').value-1;
  node('path',{d:'M'+X(s)+' 12V148',stroke:'#7185a0','stroke-dasharray':'3 3'});
  for(const [j,p] of g.plot.entries()){const v=p.points[k][s][mode];if(v!=null)node('circle',{cx:X(s),cy:Y(v),r:3.6,stroke:'white',fill:colors[j%colors.length]})}
  svg.onpointermove=e=>{const rect=svg.getBoundingClientRect(),i=Math.min(n,Math.max(1,1+Math.round(((e.clientX-rect.left)*496/rect.width-32)*(n-1)/448)));if(i!==+$('cursor').value){$('cursor').value=i;charts()}};
 }
 const i=+$('cursor').value-1;$('pos').textContent='第 '+(i+1)+' 场';
 table('values',['选手',...names],g.plot.map(p=>[p.name,...p.points.map(a=>pct(a[i][mode]))]));
 const [match,seats]=g.locations[i];
 $('values').querySelectorAll('tbody tr').forEach((tr,j)=>{
  const p=g.plot[j];
  for(const [k,a] of p.points.entries()){
   const [,,tic,episode]=a[i];if(tic==null)continue;
   const cell=tr.cells[k+1],text=cell.textContent;cell.replaceChildren();
   const link=el(cell,'a',text);link.href='http://127.0.0.1:@port/?'+new URLSearchParams({match,p:seats[p.uid],tic,episode,tab:'mind',view:'mind'});
   link.target='_blank';link.rel='noopener';link.title='查看第 '+tic+' 刻的结算';
  }
 });
}
function render(){
 g=groups[+$('career').value];const c=g.count, n=g.plot.length;
 $('meta').textContent=[g.model,g.map,n+' 人',g.n+' 场','首末种子 '+g.seeds.join(' → '),g.id].join('　·　');
 $('stats').replaceChildren();
 for(const [title,v,caption] of [['存活采样',num(c.live),'共 '+num(c.frames)+' 帧'],['可归名命中',ratio(c.hit_known,c.hit),num(c.hit_known)+' / '+num(c.hit)],['重排翻转',ratio(c.flip,c.multi),num(c.flip)+' / '+num(c.multi)+' 多候选帧'],['翻转且更换目标类别',num(c.flip_goal),'占翻转 '+ratio(c.flip_goal,c.flip)]]){
  const a=el($('stats'),'article');el(a,'small',title);el(a,'strong',v);el(a,'small',caption)
 }
 $('legend').replaceChildren();
 for(const [j,p] of g.plot.entries()){const s=el($('legend'),'span');dot(s,j);s.append(p.name)}
 $('cursor').max=g.n;$('cursor').value=g.n;charts();
 table('dispersion',['欲望','场内','局末','最后一场','个体内','个体间','相邻局相关','曾达 90','曾达 100'],g.groups.map((r,k)=>[names[k],pct(r.live_mean),pct(r.end_mean),pct(r.final),pct(r.within),pct(r.between),fmt(r.lag1)+' ('+r.lag1_n+')',r.first_90,r.first_100]));
 table('individual',['选手','欲望','初值','最后一场','局末均值','局末标准差','相邻局相关','首次 0','首次 ≥90','首次 100'],g.people.map(r=>[r.name,r.kind==='改善'?'变化':r.kind,pct(r.initial),pct(r.final),pct(r.end_mean),pct(r.end_sd),fmt(r.lag1),r.first_zero,r.first_90,r.first_100]));
 $('growth').hidden=!g.groups.some(r=>r.episodes);
 table('bounds',['欲望','已评价','截断','浮点停滞','固定组'],g.groups.map((r,k)=>[names[k],r.evaluated,r.clipped,r.stalled,r.frozen]));
 table('episodes',['欲望','可评估 / 记录','人均每场','正 / 负 / 零','实际升 / 降','响应 / 反向','幅度'],g.groups.map((r,k)=>[names[k],r.evaluated+' / '+r.episodes,fmt(r.evaluated/r.person_rounds),[r.positive,r.negative,r.neutral].join(' / '),r.up+' / '+r.down,r.responded+' / '+r.reverse,pct(r.reverse_step)]));
 $('audit').textContent='存活且已提交行动 '+num(c.submitted)+' 帧。受伤可归名 '+num(c.hurt_known)+' / '+num(c.hurt)+'。匿名命中与实名击杀同刻 '+num(c.unnamed_hit_with_kill)+' 条命中。'+(g.model.startsWith('v3')?'具名且带有效扣血量的命中 '+num(c.hit_effective)+' / '+num(c.hit)+'。有个人贡献回执的击杀 '+num(c.kill_receipt)+' / '+num(c.kill)+'。':'');
 $('samples').replaceChildren();
 for(const s of g.samples){const a=el($('samples'),'article'),link=el(a,'a',s.tag+' ↗');link.href=s.url;link.target='_blank';link.rel='noopener';el(a,'small',[s.name,'第 '+s.round+' 场',s.seat,'第 '+s.tic+' 刻'].join(' · '));el(a,'p',s.note)}
 $('cost').textContent='主循环 '+fmt(g.ms,3)+' ms / 人帧，含引擎与记录。压缩轨迹 '+fmt(g.bytes/1048576,1)+' MiB，含观察者。录像 '+g.video+' 场。清单异常 '+g.anomalies+' 条。';
}
groups.forEach((x,i)=>{const title=x.name.includes(x.model)?x.name:x.name+' · '+x.model;el($('career'),'option',title+' · '+x.n+' 场').value=i});
$('zoom').onclick=()=>{zoom=!zoom;$('zoom').setAttribute('aria-pressed',zoom);charts()};
$('compare').hidden=groups.length<2;
$('metric').onchange=()=>table('comparison',['组别','场次',...names,'移除意图分后翻转'],groups.map(x=>[x.model,x.n,...x.groups.map(d=>pct(d[$('metric').value])),num(x.count.flip)+' / '+num(x.count.multi)]));
$('metric').onchange();
$('career').onchange=render;$('cursor').oninput=charts;$('end').onclick=()=>{mode=0;charts()};$('avg').onclick=()=>{mode=1;charts()};render();
</script></body></html>"""


if __name__ == "__main__":
    main()
