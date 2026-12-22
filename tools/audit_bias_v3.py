"""Audit frozen square-product/2 archives without loading a brain or game.

Observer state is used only in loss_bound(), never in the participant replay.
All substitutions hold the archived before/E/I/C and subsequent history fixed.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
from math import dist, isclose
from pathlib import Path

from mindtrace.archive import read_trace
from mindtrace.replay import decode_packet
from mindtrace.settings import HOME
from tools.report_v3 import history


POLICY = "square-product/2"
COUNTERS = """
lives respawns episode_count hunts failed failed_unknown failed_evaluated
observer_cross_life observer_missing observer_inconsistent observer_checked
hp_mismatch score_flip delta_flip
shot_frames shot_unpaired shot_with_command shot_no_command tracking_no_command
tracking_same tracking_switched tracking_no_prior tracking_unknown
zero_scored zero_no_submit zero_no_submit_negative zero_unknown_target
med_routes med_evaluated med_zero_i med_improve_support med_support_zero_i
escape_routes escape_multi escape_evaluated escape_multi_evaluated
change_records change_evaluated change_net
weapon weapon_net reborn_weapon reborn_weapon_net repeat_weapon repeat_weapon_net
armor armor_net ammo ammo_net other other_net
""".split()


def loss_value(ep, hp):
    """Pinned /2 rule for an unsuccessful pursuit, independent of future revisions."""
    before, effort, support = ep["before"], ep["E"], ep["I"]
    reward = .8 * min(hp / 100., 1.) ** 2
    positive = .4 * (reward * (.2 + effort) * (1 + .5 * support))
    frustration = support * effort * (1 - reward)
    score = (positive - (frustration + ep["C"]) * (1 - before)) * (1 - before)
    after = min(1., max(0., before + ep["rate"] * score))
    return score, after - before


def loss_bound(ep, window, seat, counts):
    """Treat missing telemetry and multiple victim lives as exclusions, not zero."""
    counts["failed"] += 1
    if ep["R"] is None:
        counts["failed_unknown"] += 1
        return dict(result="暂停评价")
    counts["failed_evaluated"] += 1
    target = ep["target"]
    hp = ep["evidence"]["个人有效贡献（HP）"]
    if not isclose(loss_value(ep, hp)[0], ep["score"], abs_tol=1e-12):
        raise ValueError(f"归档评分不符合 /2 公式 {ep['end']}")
    if len({w["life"][target] for w in window}) != 1:
        counts["observer_cross_life"] += 1
        return dict(result="目标生命号变化", lower_hp=hp)
    # A command starts *after* that sample's event list. A hunt opened by a
    # named hit already includes the first sample's incoming damage.
    incoming = window if "event" in ep["start"] else window[1:]
    hits = [(w["tic"], amount) for w in incoming for amount in w["damage"].get((seat, target), ())]
    # The engine reserves -1 for unavailable attribution, e.g. a second
    # splash victim after the shooter was killed by their own rocket.
    if not all(w["valid"] for w in incoming) or any(
            type(amount) is not int or amount < 0 for _, amount in hits):
        counts["observer_missing"] += 1
        return dict(result="观察者证据缺失", lower_hp=hp)
    actual = sum(amount for _, amount in hits)
    info = dict(lower_hp=hp, audit_hp=actual, damage_samples=" ".join(f"{t}/{n}" for t, n in hits))
    if actual < hp:
        counts["observer_inconsistent"] += 1
        return dict(info, result="观察者小于下界，待查")
    counts["observer_checked"] += 1
    counts["hp_mismatch"] += actual != hp
    score, delta = loss_value(ep, actual)
    flip = ep["score"] * score < 0
    counts["score_flip"] += flip
    counts["delta_flip"] += (ep["after"] - ep["before"]) * delta < 0
    return dict(info, result="评价异号" if flip else "未见异号", alt_score=score, alt_delta=delta)


def movement(previous, frame):
    """The original work gate uses the preceding body command and measured motion."""
    if not previous or previous["self"]["life"] != frame["self"]["life"] or not previous["submitted"]:
        return False
    if not previous["body"]["move"].startswith(("直达", "沿路径")) or not any(previous["action"][1:3]):
        return False
    return dist([previous["self"][k] for k in ("x", "y")],
                [frame["self"][k] for k in ("x", "y")]) >= 1.


def aim(frame):
    """Intended command target only. No projectile-target claims."""
    b = frame["brain"]
    if not frame["submitted"] or not frame["action"][0]:
        return None
    if "交火" in b["options"][0]["terms"]:
        return b["focus"]
    # For backing away or resupplying the focus need not be the aimed-at enemy.
    possible = {v["id"] for v in frame["visible"]
                if v["kind"] == "enemy" and b["look"] == [v["x"], v["y"]]}
    return next(iter(possible)) if len(possible) == 1 else "?"


def action(previous, frame):
    """Return the preceding action as of this sample, with the motion gate applied."""
    b = previous["brain"]
    work = dict(attack=aim(previous), tracking=None, med=None, escape=None)
    if movement(previous, frame) and b["options"]:
        choice = b["options"][0]
        if b["tactic"] in ("接近", "追踪"):
            work["tracking"] = b["target"]
        if "安全" in choice["terms"]:
            work["escape"] = b["focus"]
        if "补给" in choice["terms"] and any(s["kind"] == "改善" and s["points"] > 0
                                           for s in choice["support"]):
            work["med"] = b["focus"]
    return work


def audit_shot(work, prior, counts):
    counts["shot_frames"] += 1
    if work is None:
        counts["shot_unpaired"] += 1
    elif work["attack"]:
        counts["shot_with_command"] += 1
    else:
        counts["shot_no_command"] += 1
        target = work["tracking"]
        if target:
            counts["tracking_no_command"] += 1
            category = ("no_prior" if prior is None else "unknown" if prior == "?" else
                        "same" if prior == target else "switched")
            counts["tracking_" + category] += 1
            return dict(result=category, target=target, prior_attack=prior)


def audit_zero(ep, commands, counts):
    counts["zero_scored"] += 1
    attacks = [work["attack"] for work in commands if work["attack"]]
    if ep["target"] in attacks:
        return
    if "?" in attacks:
        counts["zero_unknown_target"] += 1
        return dict(result="有攻击指令，对象未知")
    counts["zero_no_submit"] += 1
    counts["zero_no_submit_negative"] += ep["score"] < 0
    return dict(result="段内未向该目标提交攻击", prior_attack=" ".join(sorted(set(attacks))))


def audit_change(ep, life, seen, counts):
    """One mutually exclusive bin per evaluated change, plus two weapon subsets."""
    counts["change_records"] += 1
    if ep["R"] is None:
        return
    counts["change_evaluated"] += 1
    delta = ep["after"] - ep["before"]
    counts["change_net"] += delta
    ev = ep["evidence"]
    slots = set(ev.get("新增可用武器槽", "").split(",")) - {"", "无"}
    group = ("weapon" if slots else "armor" if ev.get("护甲净增") else
             "ammo" if ev.get("弹药池净增") else "other")
    counts[group] += 1
    counts[group + "_net"] += delta
    if slots:
        repeated = sorted(w for w in slots if w in seen and seen[w] < life)
        for w in slots:
            seen.setdefault(w, life)
        if life > 1:
            counts["reborn_weapon"] += 1
            counts["reborn_weapon_net"] += delta
        if repeated:
            counts["repeat_weapon"] += 1
            counts["repeat_weapon_net"] += delta
        return dict(result=group, slots=",".join(sorted(slots)), repeated=",".join(repeated))
    return dict(result=group)


def audit_routes(ep, commands, counts):
    if ep["evidence"].get("补给类别") == "medkit":
        counts["med_routes"] += 1
        if ep["R"] is None:
            return
        counts["med_evaluated"] += 1
        supported = any(w["med"] == ep["target"] for w in commands)
        counts["med_zero_i"] += ep["I"] == 0
        counts["med_improve_support"] += supported
        counts["med_support_zero_i"] += supported and ep["I"] == 0
        return dict(result="医疗路线", improve_support=supported)
    if not ep["target"] or not ep["target"].startswith("P"):
        return
    targets = sorted({w["escape"] for w in commands if w["escape"]})
    multi = len(targets) > 1
    counts["escape_routes"] += 1
    counts["escape_multi"] += multi
    if ep["R"] is not None:
        counts["escape_evaluated"] += 1
        counts["escape_multi_evaluated"] += multi
    return dict(result="撤离多对象" if multi else "撤离", escape_targets=" ".join(targets))


def observer(m, folder):
    result = []
    for f in read_trace(folder / "observer.gz", decode=decode_packet):
        amounts = defaultdict(list)
        for event in f["truth"]:
            if event["type"] == "damage":
                amounts[event["actor"], event["target"]].append(event.get("raw", {}).get("effective"))
        result.append(dict(tic=f["tic"], life={p["id"]: p["life"] for p in f["world"]},
                           damage=amounts, valid=m["enhanced"] and not m["anomalies"]))
    if len(result) != m["frames"]:
        raise ValueError(f"观察者轨迹不完整 {m['id']}")
    return result


def audit_player(m, p, folder, world):
    seat = p["id"]
    info = dict(career=m["career"], model=m["model"], round=m["round"], match=m["id"],
                seat=seat, uid=p["uid"], name=p["name"])
    counts = Counter(dict.fromkeys(COUNTERS, 0))
    commands, seen, cases = [], {}, []
    previous = last_attack = None
    samples = 0
    for i, f in enumerate(read_trace(folder / f"{seat}.gz", decode=decode_packet)):
        samples += 1
        tic, life = f["tic"], f["self"]["life"]
        if ((f["origin"]["match"], f["origin"]["uid"], f["self"]["id"]) != (m["id"], p["uid"], seat)
                or tic != m["first_tic"] + i*m["step"] or tic != world[i]["tic"]):
            raise ValueError(f"个人档案时间或身份不一致 {info} {tic}")
        new_life = not previous or life != previous["self"]["life"]
        if new_life:
            counts["lives"] += 1
            counts["respawns"] += previous is not None
            last_attack = None
        if previous:
            commands.append(action(previous, f))
            if not new_life and commands[-1]["attack"]:
                last_attack = commands[-1]["attack"]
        if any(e["type"] == "shot" for e in f["events"]):
            detail = audit_shot(None if new_life else commands[-1], last_attack, counts)
            if detail:
                cases.append(dict(info, tic=tic, life=life, topic="shot", **detail))

        for index, ep in enumerate(f["brain"]["episodes"]):
            if ep["policy"] != POLICY:
                raise ValueError(f"不能混用公式版本 {info} {ep['policy']}")
            counts["episode_count"] += 1
            start = ep["start"]["tic"]
            first = (start - m["first_tic"]) // m["step"]
            if not 0 <= first <= i or world[first]["tic"] != start:
                raise ValueError(f"找不到经历起点 {info} {start}")
            work = commands[first:i]
            loc = dict(info, tic=tic, life=life, episode=index, start=start, target=ep["target"],
                       outcome=ep["outcome"], R=ep["R"], I=ep["I"], score=ep["score"],
                       delta=ep["after"]-ep["before"])
            if ep["kind"] == "杀戮":
                counts["hunts"] += 1
                if ep["outcome"] == "未完成":
                    detail = loss_bound(ep, world[first:i+1], seat, counts)
                    cases.append(dict(loc, topic="lower", **detail))
                    if ep["R"] == 0:
                        detail = audit_zero(ep, work, counts)
                        if detail:
                            cases.append(dict(loc, topic="zero", **detail))
            elif ep["kind"] == "改善":
                detail = audit_change(ep, life, seen, counts)
                if detail:
                    cases.append(dict(loc, topic="change", **detail))
            elif ep["kind"] == "求生":
                detail = audit_routes(ep, work, counts)
                if detail:
                    cases.append(dict(loc, topic="survival", **detail))
        previous = f
    if samples != m["frames"]:
        raise ValueError(f"个人轨迹不完整 {info}")
    return dict(info, **counts), cases


def analyze(m):
    if m["config"].get("growth") != POLICY or not m["model"].startswith("v3-"):
        raise ValueError(f"仅支持 V3 的 {POLICY} 归档 {m['id']}")
    folder = HOME / m["id"]
    world = observer(m, folder)
    return [audit_player(m, p, folder, world) for p in m["players"]]


def fraction(x, n):
    return x / n if n else None


def summarize(rows):
    result = []
    for key in dict.fromkeys(r["career"] for r in rows):
        group = [r for r in rows if r["career"] == key]
        sums = {k: sum(r[k] for r in group) for k in COUNTERS}
        if sums["failed_evaluated"] != sum(sums[k] for k in (
                "observer_checked", "observer_cross_life", "observer_missing", "observer_inconsistent")):
            raise ValueError("未完成事件的分母不闭合")
        if sums["tracking_no_command"] != sum(sums["tracking_" + k] for k in (
                "same", "switched", "unknown", "no_prior")):
            raise ValueError("实发采样分母不闭合")
        if not isclose(sums["change_net"], sum(sums[k + "_net"] for k in (
                "weapon", "armor", "ammo", "other")), abs_tol=1e-10):
            raise ValueError("变化的分项净增与总和不一致")
        shares = {k + "_share": fraction(sums[k + "_net"], sums["change_net"])
                  for k in ("weapon", "reborn_weapon", "repeat_weapon", "armor", "ammo", "other")}
        result.append(dict(career=key, model=group[0]["model"], rounds=max(r["round"] for r in group),
                           person_rounds=len(group), **sums, **shares,
                           flip_rate=fraction(sums["score_flip"], sums["observer_checked"]),
                           switched_rate=fraction(sums["tracking_switched"],
                                                  sums["tracking_same"] + sums["tracking_switched"]),
                           med_rate=fraction(sums["med_support_zero_i"], sums["med_evaluated"]),
                           escape_rate=fraction(sums["escape_multi"], sums["escape_routes"])))
    return result


def write(path, rows):
    fields = list(dict.fromkeys(k for row in rows for k in row))
    temp = path.with_suffix(".tmp")
    with temp.open("w", encoding="utf-8-sig", newline="") as fp:
        out = csv.DictWriter(fp, fieldnames=fields)
        out.writeheader()
        out.writerows(rows)
    temp.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--career", action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--through", type=int)
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    if args.output.resolve().is_relative_to(HOME.resolve()):
        parser.error("输出目录不能位于比赛档案内")
    if (args.through is not None and args.through < 1) or args.workers < 1:
        parser.error("局数与并发数应为正整数")
    jobs = [m for key in dict.fromkeys(args.career) for m in history(key, args.through)]
    rows, cases = [], []
    with ProcessPoolExecutor(args.workers) as pool:
        for n, players in enumerate(pool.map(analyze, jobs), 1):
            for row, examples in players:
                rows.append(row)
                cases.extend(examples)
            if n % 10 == 0:
                print(f"{n}/{len(jobs)}", flush=True)
    summary = summarize(rows)
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    write(out / "summary.csv", summary)
    write(out / "rounds.csv", rows)
    write(out / "cases.csv", cases)
    (out / "README.md").write_text(NOTES, encoding="utf8")
    for s in summary:
        print(s["model"], s["rounds"], "场，评价异号", s["score_flip"], "/", s["observer_checked"],
              "，复生重获同槽武器净贡献比", s["repeat_weapon_share"])


NOTES = """# 证据偏差审计 · square-product/2

只读已提交的个人轨迹与观察者档案。每组、每人每场和事件定位分别见 [summary.csv](summary.csv)、
[rounds.csv](rounds.csv)、[cases.csv](cases.csv)。原始分数与欲望保留内部量纲，欲望乘 100 后才是界面读数。
空白表示缺失、未评价或不适用，分母为零时比例也留空。各计数描述给定生涯，同一人的相邻时刻不独立。
cases 的 tic 为感知采样刻，episode 为该帧的结算序号，从 0 开始。topic 各自抽取证据，不能把所有行相加当作经历总数。

## 下界与离线假设

hunts 中只取结果为「未完成」的 failed。failed_unknown 的 R 为空，不计作零。
failed_evaluated 排除观察期间目标换命、引擎证据缺失或清单异常、观察者合计小于私人下界的冲突项，
分别记为 observer_cross_life、observer_missing 和 observer_inconsistent。剩余 observer_checked 才进入离线比较。
按同一攻击者和目标自经历开始至结算，累计观察者原始 damage.effective。负值为缺失标志，整段排除。开端为事件则含起始采样，
开端为行动则从下一采样开始。区间内没有同对象伤害记录且引擎记录完整时作零。
damage_samples 逐条列出采样刻/实扣 HP。hp_mismatch 是合计和私人下界不等的条数。

只在这里用观察者数据，代入未完成回报 0.8 × min(HP/100, 1)²。
固定该次结算的原欲望、投入、支持、代价及学习率，独立按 /2 公式重算。
score_flip、delta_flip 分别统计评价分和截断后变化量严格异号的次数，零与非零之间转换不计。
flip_rate 的分母为 observer_checked。替代分数 alt_score 和替代变化 alt_delta 仅描述该条对证据的敏感性，
不代表角色知道全局真相，也没有向后推演比赛。

## 实发与攻击指令

shot_frames 按有实发反馈的采样计，同采样多发只计一次。shot_unpaired 排除首帧及换命断点。
shot_no_command 为上一采样没有提交攻击的次数。tracking_no_command 是其中同时向某对象接近或追踪，
且满足原版身体投入门槛的次数。将该对象与本命最近一次已提交攻击的瞄准对象比较，
tracking_same、tracking_switched、tracking_unknown、tracking_no_prior 分别表示相同、切换、
瞄准对象不可判和没有较早攻击。switched_rate 只除以前两类之和。瞄准对象来自交火候选的焦点，
其他攻击则要求瞄准坐标与当时唯一可见敌人精确对应。此处不推定弹丸实际归属。

zero_scored 是未完成且 R 确为零的段。zero_no_submit 是从起始指令到结算前都没有对该目标提交攻击，
且段内不存在未知瞄准对象的段。zero_unknown_target 单列无法判定者。zero_no_submit_negative 计负评价，
未必都让欲望下降，零边界会截断。此检查不能排除段外早发射的弹丸。

## 变化与重新获得武器

change_net 是所有已评价「改善」的有符号实际变化量之和。按新增可用武器槽、净增护甲、
净增弹药、其他的先后次序互斥归类，每条经历只计一次。混合收益按此优先级整条归入，
未拆算各物品的边际收益。weapon_net、armor_net、ammo_net、other_net 加总应等于 change_net。
各 share 分母均为 change_net，因有负项，比例可能超过 1。

reborn_weapon 包括本场第 2 条及以后生命获得任一新增可用武器槽。repeat_weapon 进一步要求
至少一个槽在本场同一人先前生命中已有新增记录。二者是 weapon 的嵌套子集，不能相加。
lives 和 respawns 分别为采样到的生命数和重生次数。净差无法确认拾取物身份，也不能由此推断死亡获益。

## 支持错位与撤离对象

med_routes 含医疗路线的未评记录。med_evaluated 中，med_zero_i 为求生参与度等于零，
med_improve_support 要求该段至少一次实际移向同一医疗对象的直接补给候选带正的改善意图分。
med_support_zero_i 是两者交集，med_rate 分母为 med_evaluated。仅顺路经过不视为直接支持。

escape_routes 取存有对手对象的求生撤离段，以实际通过移动门槛的「安全」候选观察对象集合。
escape_rate 为 escape_multi 除以 escape_routes。仅已评价者另见 escape_multi_evaluated 与 escape_evaluated。
多个对象表示段内撤离焦点变动，不证明其中任何一人造成了本段代价。
"""


if __name__ == "__main__":
    main()
