"""Small, reproducible career experiment. No policy gains are claimed from one round."""
import argparse
import random

from mindtrace import career
from mindtrace.arena import MAPS
from mindtrace.archive import save
from mindtrace.archive import read_trace
from mindtrace.run import run
from mindtrace.settings import DEFAULT, HOME, KEYS, new_id


def select_one(previous, roles, seed):
    """Latest-match frags only; damage and seat order break ties. Illustrative."""
    ranked = sorted(previous["players"], key=lambda p: (p["frags"], p["damage"]), reverse=True)
    parent, retired = ranked[0], ranked[-1]
    rng = random.Random(seed)
    gene = rng.choice(KEYS)
    traits = parent["traits"].copy()
    # Exactly one bounded mutation, directed inward at a boundary.
    step = .1 if traits[gene] < .1 else -.1 if traits[gene] > .9 else rng.choice([.1, -.1])
    traits[gene] = round(traits[gene] + step, 6)
    child = dict(uid=career.identity(), name=f"新星{previous['round']+1}", traits=traits)
    event = dict(parent=parent["uid"], retired=retired["uid"], newcomer=child["uid"],
                 gene=gene, step=step, seed=seed, archive=previous["id"],
                 rule="上一场击杀数，其次伤害，最终同分按席位顺序")
    return [child if p["uid"] == retired["uid"] else p for p in roles], event


def play_round(key, *, seconds, seed, selection=False, evaluate=False, name="走廊尽头", arena=None):
    spec = dict(DEFAULT, career=key, seconds=seconds, seed=seed, career_name=name)
    if key != "new":
        previous = career.latest(HOME, key)
        if selection:
            if previous.get("anomalies") or not previous["trace"]:
                raise ValueError("选拔依据需要完整且无异常的轨迹")
            first = next(read_trace(HOME / previous["id"] / "observer.gz"))
            if any(p["dead"] for p in first["world"]):
                raise ValueError("上一场有开局死亡，跳过选拔，请先安排普通比赛")
        roles = career.roster(previous)
        spec.update(players=roles[1:]+roles[:1], previous=previous["id"],
                    map="map02" if previous["map"] == "map01" else "map01")
    if evaluate:
        # A separately identified baseline never touches the master roster.
        spec.pop("career")
        spec.pop("previous")
        spec["map"] = "map02"
        spec["evaluation_of"] = previous["id"]
    if arena is not None:
        if arena not in MAPS:
            raise ValueError("未知地图")
        spec["map"] = arena
    folder = HOME / new_id()
    folder.mkdir(parents=True)
    save(folder / "spec.json", spec)
    result = run(spec, folder, video=not evaluate, trace=True,
                 replacement=select_one if selection else None)
    if evaluate:
        assert previous == career.latest(HOME, key)
        assert career.read(folder / "before.json") == {}
        assert not result["career"]
        assert not set(p["uid"] for p in roles).intersection(p["uid"] for p in result["players"])
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--career", default="new")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--seconds", type=int, default=22)
    ap.add_argument("--name", default="走廊尽头")
    ap.add_argument("--map", choices=sorted(MAPS), help="指定本场地图，省略时保留原轮换规则")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--select", action="store_true")
    mode.add_argument("--evaluate", action="store_true")
    args = ap.parse_args()
    if (args.select or args.evaluate) and args.career == "new":
        ap.error("请提供已存在的生涯编号")
    m = play_round(args.career, seconds=args.seconds, seed=args.seed, name=args.name,
                   selection=args.select, evaluate=args.evaluate, arena=args.map)
    print(m["id"], m["career"], m["round"], m["map"], m["tics_per_sec"],
          [(p["name"],p["frags"]) for p in m["players"]], m.get("selection",""))


if __name__ == "__main__":
    main()
