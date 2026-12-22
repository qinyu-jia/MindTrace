"""Build a local Markdown report from the CSVs. No engine or browser required."""
import csv
from collections import Counter
from statistics import mean
from tools.audit_drives import OUT, HOME, GROUPS, KINDS, loads, write


def read(name):
    with (OUT/(name+".csv")).open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def total(rows, name):
    return sum(int(r[name]) for r in rows)


def danger_history(obs):
    """Only the archived player's own counters, including the prior in V2."""
    for row in obs:
        folder = HOME / row["match"]
        ids = {p["id"]:p["uid"] for p in loads((folder/"manifest.json").read_bytes())["players"]}
        actor = ids[row["seat"]]
        for p in loads((folder/"after.json").read_bytes())[actor]["people"]:
            lost = p["taken"] + 40*p["losses"] + 60
            weight = lost + p["dealt"] + 40*p["wins"] + 60
            yield dict(round=row["round"], match=row["match"], actor=actor, opponent=p["uid"],
                       taken=p["taken"], dealt=p["dealt"], wins=p["wins"], losses=p["losses"],
                       danger=lost/weight, extra_loss=(lost+40)/(weight+40)-lost/weight)


def report():
    obs, replay, history = map(read, ("observations", "replay", "history_changes"))
    assert len(obs) == 400 and len(replay) == 7200
    assert len({(r["match"],r["seat"],r["group"],r["via"]) for r in replay}) == len(replay)
    assert total(obs,"frames")==315200
    alive = total(obs,"alive")
    for name in ["legacy", *GROUPS]:
        for v in "10":
            rs = [r for r in replay if r["via"]==v and r["group"]==name]
            assert total(rs,"alive")==alive and total(rs,"frames")==315200
    assert not total([r for r in replay if r["group"]=="legacy" and r["via"]=="1"],"vs_archive")
    assert not any(r["round"]=="1" for r in history)
    segments = read("segments")
    assert total(segments, "frames") == alive
    assert len(segments)==18101 and sum(r["frames"]=="1" for r in segments)==2130
    assert len(read("third_party")) == 338
    assert any(r["round"]=="100" and r["seat"]=="P3" and r["tic"]=="175"
               and r["mode"]=="no_intents" for r in history)
    multi = total(obs, "multi")
    def pct(n, d):
        return f"{n:,} ({n/d:.2%})"
    yield f"""# MindTrace · 百局离线审计

MAP04，100 场 × 45 秒，4 名选手轮换席位。315,200 帧，存活 {alive:,} 帧。原版连续跨局复算在六字段决策签名上与档案逐帧一致。以下对照都保持原有观察、实际身体反馈和物品消失输入，不能推断替代策略的胜负或后续真实轨迹。相关连续帧不能当作独立样本。

## 01 过去在什么时候改变了选择

第 99 场（20261221-011014-f233d9）回声 P4 对游隼 P1。1431 刻确认击杀者后形成杀意，1557 刻重遇，形成交战意图。第 100 场（20261221-011028-95cf5e）回声 P3 对游隼 P4。175 刻，生命 65，接近并途经火箭筒与后退射击同时可行。以下从第 100 场开局只清除指定对手的继承意图，沿用旧版身体差分。

|移除游隼的继承意图|途经火箭筒接近|脱离危险|首选|首次偏离原签名|
|---|---:|---:|---|---|"""
    echo = read("echo175")
    for removed in ("无","杀戮","交战","杀戮+交战"):
        rows = [r for r in echo if r["via"]=="1" and r["removed"]==removed]
        a = next(float(r["score"]) for r in rows if "接近" in r["plan"] and "RocketLauncher" in r["plan"])
        b = next(float(r["score"]) for r in rows if "脱离危险" in r["plan"])
        yield f'|{removed}|{a:.4f}|{b:.4f}|{"接近" if a>b else "撤退"}|{rows[0]["first_vs_archive"] or "截至 175 刻无"}|'
    yield """
两种首选都请求开火。移除杀意同时降低了两边的分数。单独移除交战意图足以翻转选择。直接接近只有 18.7165 分，顺路补给毛收益 23.4897，扣除绕行、暴露、延误后净增 0.8716。关闭顺路选项的连续复算早在 155 刻已偏离，不能与 175 刻的局部重排混用。见 [全部候选](echo175.csv)。

反例也很重要。回声对灯塔的杀意可追到第 97 场 P2 第 27 刻。第 100 场第 679 刻，仅去掉上局继承的直接意图分量，攻击仍领先撤退（18.9167 对 16.8944）。第 689 刻回声转去避险，同一杀意仍然存在。691 刻重新选择灯塔，715 刻确认击杀后意图结束。追溯到起点不等于该起点决定了每帧的选择。

## 02 新规则下锁定欲望

每组从第 1 场建立自己的心智，按 uid 连续传递 100 场。除旧版外均已修复跨生命差分。锁定组拦截欲望更新，保留意图形成、衰减、对象绑定和选择。单项组该项为 1，其余为 0。比较基准是同样顺路开关下修复后的动态组。签名包括主目标、战术、对象、注意对象、开火请求与途经物，不包括位置、得分和身体指令。每列分母均为全部存活帧。

|条件|顺路开 · 签名变化|顺路开 · 主目标变化|顺路关 · 签名变化|顺路关 · 主目标变化|
|---|---:|---:|---:|---:|"""
    labels = {"legacy":"旧版动态","dynamic":"修复后动态","zero":"全 0","half":"全 50","full":"全 100"}
    for name in ["legacy", *GROUPS]:
        cells = [labels.get(name,name+"独高")]
        for v in "10":
            rs = [r for r in replay if r["via"]==v and r["group"]==name]
            cells.extend(pct(total(rs,k),alive) for k in ("changed","goal"))
        yield "|"+"|".join(cells)+"|"
    yield f"""
单项独高同时改变了其余三维，不能解释为该项的独立边际效应。锁定 0 与从 0 出生后允许成长也回答不同问题。[逐人逐局结果](replay.csv) 中 changed 相对同开关动态组，vs_archive 始终相对原始录像签名。

## 03 旧版档案的局部重排与历史重置

固定原候选，等分时按原生成顺序。{multi:,} 个多候选帧中，去掉全部意图加分翻转 {pct(total(obs,"flip"),multi)}，其中主目标改变 {total(obs,"goal"):,}。先排除顺路候选再移除加分，翻转 {pct(total(obs,"direct_flip"),total(obs,"direct_multi"))}。排除顺路候选本身改变主目标、战术或对象 {pct(total(obs,"via_main"),multi)}。

按 I' = I(1-S)+S 拆分上局继承分量，逐帧衰减、每次强化乘 1-S、意图结束清零。只减掉其在既有支持项的直接分数，不重新匹配通用意图。{total(obs,"carry_present"):,} 帧有贡献，{total(obs,"carry_flip")} 帧翻转，{total(obs,"carry_goal")} 帧改变主目标。详见 [事件索引](markers.csv)。

另一组从各局原版开局快照连续重算当局，不把替代结果传入下局。首局无历史且没有偏差，以下分母排除首局。[所有变化帧](history_changes.csv)。
"""
    for mode, label in (("no_intents","清空继承意图"),("no_history","重置整份跨局心智")):
        rows = [r for r in history if r["mode"]==mode]
        yield f'- {label}后，签名变化 {pct(len(rows),sum(int(r["alive"]) for r in obs if r["round"]!="1"))}，主目标变化 {total(rows,"goal"):,} 帧。'
    yield """
## 04 欲望与经历证据

原版存活帧场内均值，先对每场等间隔采样求均值，再对每人的百场等权平均。[每场首个采样、均值、标准差与局末值](observations.csv)。

|选手|杀戮|求生|交战|改善|
|---|---:|---:|---:|---:|"""
    for player in sorted({r["player"] for r in obs}):
        yield "|"+"|".join([player]+[f'{mean(float(r[k+"_mean"]) for r in obs if r["player"]==player):.2%}' for k in KINDS])+"|"
    markers = read("markers")
    marks = Counter(r["kind"] for r in markers)
    assert sum(r["kind"]=="再选同一对手" and r["detail"].endswith("True")
               for r in markers)==3729
    danger = list(danger_history(obs))
    write("danger.csv",danger)
    early = {(r["actor"],r["opponent"]):r["danger"] for r in danger if r["round"]=="30"}
    final = [r for r in danger if r["round"]=="100"]
    largest = max(abs(r["danger"]-early[r["actor"],r["opponent"]]) for r in final)
    yield f"""
- 原版 {total(obs,"spawn"):,} 次重生中，{total(obs,"spawn_recovery")} 次触发恢复，{total(obs,"spawn_shortage"):,} 次触发补给缺口更新。新比赛会按生命编号隔离身体状态。
- [连续行动段](segments.csv) 按同生命、相同主目标与对象分段，共 18,101 段，其中 2,130 段只有一帧。事件列按到达采样统计，不能归给同帧刚选出的动作。4,057 次重新选择同一对手，3,729 次能在前段末与新段首找到相同杀意来源。
- 回声第 100 场第二条命 82 帧请求开火、58 帧提交、28 次命中反馈。第三条命 67 帧请求、37 帧提交、0 次命中。提交也不等于实际射出一发。
- 1,212 次补给转战斗，{marks["转战斗仍途经"]} 次仍途经原物品，{marks["转战斗仍有补给候选"]} 次原物品仍可选，{marks["转战斗补给候选消失"]} 次候选消失。不能统一标记放弃。生命净增 {marks["生命净增"]} 次、新增武器槽 {marks["新增武器槽"]} 次、存活同采样受伤与击杀 {marks["同采样受伤与击杀"]} 次。这些不能证明主动换血、道具来源或因果。
- [第三人击杀交叉索引](third_party.csv) 只供观察者使用。338 次他人击杀发生在已开始且仍持续的同对象行动段内，忽略不覆盖击杀采样的段。第 100 场 1071 刻 P2 确认击杀 P1，P4 同刻私人事件为空，1099 刻仍追踪 P1。绝不能把观察者事实直接结算为 P4 的挫败。
- 第 100 场灯塔 175 刻选择绿甲，177 刻转为接近 P3 仍途经绿甲。由目标切换推断放弃会产生假阳性。

## 05 危险评价的观测限制

百局受伤事件可归因 {total(obs,"hurt_known"):,}/{total(obs,"hurt"):,}，命中事件可归因 {total(obs,"hit_known"):,}/{total(obs,"hit"):,}。计数口径包含未知来源和可能的自伤，不能据此推断漏掉了多少敌方伤害。末局保留的已归因伤害累计受 {total(final,"taken"):,}、给 {total(final,"dealt"):,}，并非真实危险度偏差的百分比。

[按身份配对的局末危险度](danger.csv) 中，第 30 至 100 场最大绝对变化为 {largest:.2%}。末局计数上单独加一次失败，不加伤害，最大变化为 {max(r["extra_loss"] for r in final)*100:.3f} 个百分点。历史权重在增长，不能据此认定完全冻结。没有向角色注入观察者信息。

## 复现

项目根目录使用项目 Python 环境依次执行以下命令。输入为原始百局 CSV 与 matches 档案，输出只写本目录。审计脚本不调用游戏引擎。

```
python -m tools.audit_experience
python -m tools.audit_drives --workers 18
python -m tools.audit_history
python -m tools.audit_echo
python -m tools.audit_report
```

本报告只覆盖当前四名选手的一条生涯。未替换欲望公式，未调整危险评价或顺路分值。经历分段是检索索引，不直接作为学习结算边界。
"""


if __name__ == "__main__":
    (OUT/"README.md").write_text("\n".join(report()), encoding="utf-8")
