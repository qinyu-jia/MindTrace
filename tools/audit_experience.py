"""Audit original V2 choices and extract observable episodes, not psychological labels."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from statistics import fmean, pstdev

from mindtrace.brain import FIGHT, FLEE, RESTOCK
from mindtrace.motives import KILL
from tools.audit_drives import HOME, KINDS, catalog, loads, read_trace, signature, write


def immediate(option):
    return sum(v for k,v in option["terms"].items() if not k.startswith("意图·"))


def inherited_points(option, inherited):
    """Direct linear contribution only. Do not substitute a generic intent."""
    return sum(.25 * part["benefit"] * inherited.get((part["kind"], part["target"]), 0.)
               for part in option["support"])


def carry_step(inherited, brain, elapsed, seats):
    # I' = I*(1-S) + S. Preserve exactly the summand originating before this round.
    decay = .5 ** (elapsed / (35 * brain["half_life"]))
    for key in inherited:
        inherited[key] *= decay
    for j in brain["journal"]:
        if j["phase"] != "意图":
            continue
        target = j["id"]
        if target and target.startswith("@"):
            target = seats[target[1:]]
        key = j["kind"], target
        if key in inherited:
            if "stimulus" in j:
                inherited[key] *= 1 - j["stimulus"]
            else:
                del inherited[key]
    for i in brain["intents"]:
        key = i["kind"], i["target"]
        assert inherited.get(key, 0.) <= i["strength"] + 1e-9


def rank(options, stats, prefix):
    if len(options) < 2:
        return
    stats[prefix+"multi"] += 1
    winner = options[0]
    best = max(options, key=lambda x:(immediate(x), -x["order"]))
    if len({round(x["score"]-immediate(x), 9) for x in options}) > 1:
        stats[prefix+"unequal"] += 1
    stats[prefix+"flip"] += best["order"] != winner["order"]
    stats[prefix+"goal"] += best["goal"] != winner["goal"]


def analyze(row):
    folder = HOME/row["编号"]
    meta = dict(round=row["场次"], match=row["编号"], player=row["选手"], seat=row["席位"])
    count = Counter()
    manifest = loads((folder/"manifest.json").read_bytes())
    seats = {p["uid"]:p["id"] for p in manifest["players"]}
    before = loads((folder/"before.json").read_bytes()).get(row["uid"], {})
    inherited = {(i["kind"],seats[i["target"]]):i["strength"] for i in before.get("intents", [])}
    runs, markers, kills = [], [], []
    alive = {k:[] for k in KINDS}
    prev = run = None
    last_fight = {}
    for f in read_trace(folder/(row["席位"]+".gz"), decode=loads):
        b, me, t = f["brain"], f["self"], f["tic"]
        opts = b["options"]
        carry_step(inherited, b, t-prev["tic"] if prev else 0, seats)
        def mark(kind, detail):
            markers.append(dict(**meta, life=me["life"], tic=t, kind=kind, detail=detail))

        count["frames"] += 1
        if prev is None:
            start = b["drives"]
        if len(opts) > 1:
            points = {o["order"]:inherited_points(o, inherited) for o in opts}
            def without_carry(o):
                return o["score"] - points[o["order"]], -o["order"]
            winner = opts[0]
            alt = max(opts, key=without_carry)
            count["carry_present"] += any(points.values())
            if alt is not winner:
                count["carry_flip"] += 1
                count["carry_goal"] += alt["goal"] != winner["goal"]
                mark("移除继承意图分量翻转", f'{signature(winner)} -> {signature(alt)}')
            rank(opts, count, "")
            direct = [o for o in opts if "via" not in o]
            rank(direct, count, "direct_")
            count["via_win"] += "via" in opts[0]
            count["via_main"] += signature(opts[0])[:3] != signature(direct[0])[:3]
            count["via_offer"] += len(opts) != len(direct)
        events = f["events"]
        for e in events:
            typ = e["type"]
            count[typ] += 1
            if typ == "kill":
                kills.append((meta["seat"], e["source"], t))
                ref = kill_origin(prev["brain"], e["source"]) if prev else ""
                mark("本人击杀", f'{e["source"]} 事件刻 {e["tic"]} 上帧杀意来源 {ref}')
            if typ in ("hit","hurt"):
                count[typ+"_known"] += bool(e["source"])
        if me["dead"]:
            prev, run = f, None
            continue
        for k in KINDS:
            alive[k].append(b["drives"][k])
        goal, target = b["goal"], b["target"]
        same = prev and prev["self"]["life"] == me["life"] and not prev["self"]["dead"]
        if prev and not same:
            count["spawn"] += 1
            count["spawn_recovery"] += any("生命或护甲增加" in j["text"] for j in b["journal"])
            count["spawn_shortage"] += any("补给缺口变化" in j["text"] for j in b["journal"])
        if same:
            old = prev["self"]
            if me["hp"] > old["hp"]:
                mark("生命净增", f'{old["hp"]}->{me["hp"]}')
            if new := set(me["weapons"])-set(old["weapons"]):
                mark("新增武器槽", ",".join(sorted(new)))
            if prev["brain"]["goal"] == RESTOCK and goal == FIGHT:
                item = prev["brain"]["target"]
                label = ("转战斗仍途经" if b.get("via") == item else
                         "转战斗仍有补给候选" if any(o["target"] == item for o in opts)
                         else "转战斗补给候选消失")
                mark(label, str(item)+" -> "+str(target))
            if any(e["type"]=="kill" for e in events) and any(e["type"]=="hurt" for e in events):
                mark("同采样受伤与击杀", str(events))
        if not run or (goal,target) != (run["goal"],run["target"]):
            run = dict(**meta, life=me["life"], start=t, end=t, goal=goal, target=target,
                       frames=0, requested=0, commands=0, submitted_fire=0, hits=0, hurt=0,
                       kills=0, alternative_supply=0, alternative_escape=0, tracking=0,
                       initial_kill_origin=kill_origin(b, target) if goal == FIGHT else "")
            runs.append(run)
            if goal == FIGHT:
                key = me["life"], target
                if key in last_fight:
                    end, origin = last_fight[key]
                    linked = origin and origin == run["initial_kill_origin"]
                    mark("再选同一对手", f'{target} 上段结束 {end} 同一杀意来源 {bool(linked)}')
        if goal == FIGHT:
            last_fight[me["life"],target] = t, kill_origin(b, target)
        run["end"] = t
        run["frames"] += 1
        run["tracking"] += b["tactic"] == "追踪"
        run["requested"] += b["fire"]
        run["commands"] += bool(f["action"][0])
        run["submitted_fire"] += bool(f["action"][0] and f["submitted"])
        run["alternative_supply"] += any(o["goal"]==RESTOCK for o in opts[1:])
        run["alternative_escape"] += any(o["goal"]==FLEE for o in opts[1:])
        for field, typ in (("hits","hit"), ("hurt","hurt"), ("kills","kill")):
            run[field] += sum(e["type"]==typ for e in events)
        prev = f
    vals = dict(**meta, alive=len(alive[KINDS[0]]))
    for k, values in alive.items():
        vals.update({k+"_first":start[k], k+"_mean":fmean(values), k+"_sd":pstdev(values),
                     k+"_end":b["drives"][k]})
    return vals, count, runs, markers, kills


def kill_origin(brain, target):
    for intent in brain["intents"]:
        if intent["kind"] == KILL and intent["target"] == target:
            ref = intent["origin"]
            return f'{ref["match"]}/{ref["player"]}/{ref["tic"]}'
    return ""


def third_party(runs, kills):
    # Offline join only. This is NOT an observation available to the pursuer.
    for r in runs:
        if r["goal"] != FIGHT:
            continue
        for actor, victim, t in kills[r["match"]]:
            if actor != r["seat"] and victim == r["target"] and r["start"] < t <= r["end"]:
                yield dict(r, killer=actor, death_sample=t)


if __name__ == "__main__":
    from collections import defaultdict
    kills = defaultdict(list)
    with ProcessPoolExecutor(6) as pool:
        data = list(pool.map(analyze, catalog()))
    names = sorted(set().union(*(c.keys() for _,c,*_ in data)))
    runs = []
    for vals, c, series, _, events in data:
        vals.update({name:c[name] for name in names})
        runs.extend(series)
        kills[vals["match"]].extend(events)
    write("observations.csv", [x[0] for x in data])
    write("segments.csv", runs)
    write("markers.csv", [m for x in data for m in x[3]])
    write("third_party.csv", list(third_party(runs, kills)))
