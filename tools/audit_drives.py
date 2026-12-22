"""Fixed-observation career replay. Never feeds alternate decisions into the game."""
import csv
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from mindtrace.archive import read_trace
from mindtrace.arena import Arena
from mindtrace.brain import Brain, Config
from mindtrace.motives import KINDS
from mindtrace.settings import ROOT, HOME

try:
    from orjson import loads
except ImportError:
    loads = json.loads

OUT = ROOT / "experiments" / "v3-audit"
GROUPS = {"dynamic": None, "zero": [0]*4, "half": [.5]*4, "full": [1]*4,
          **{k: [int(j == k) for j in KINDS] for k in KINDS}}
INPUTS = ("tic", "self", "visible", "events", "gone", "feedback")


def catalog():
    with (ROOT/"experiments/hub100/rounds.csv").open(encoding="utf-8-sig") as fp:
        return list(csv.DictReader(fp))


def signature(plan):
    return tuple(plan.get(k) for k in ("goal", "tactic", "target", "focus", "fire", "via"))


def freeze(*args, **kwargs):
    """Ignore drive shifts, retaining the production pulse and decay paths."""


def replay(job):
    uid, group = job
    result, snapshots = [], {}
    arena = Arena("map04")
    for row in catalog():
        if row["uid"] != uid:
            continue
        folder = HOME/row["编号"]
        m = loads((folder/"manifest.json").read_bytes())
        assert m["map"] == "map04"
        ids = {p["id"]:p["uid"] for p in m["players"]}
        i, p = next((i,p) for i,p in enumerate(m["players"]) if p["uid"] == uid)
        actors = {}
        for via in (True, False):
            for mode in dict.fromkeys(("dynamic", group)):
                key = via, mode
                cfg = Config(**{**m["config"], "en_route":via, "life_baseline":mode != "legacy"})
                actor = Brain(p["traits"], arena, m["seed"]+71*i, config=cfg, v2=True,
                              match=m["id"], identities=ids, snapshot=snapshots.get(key))
                if GROUPS.get(mode) is not None:
                    actor.motives.drives = dict(zip(KINDS, GROUPS[mode]))
                    actor.motives.shift = freeze
                actors[key] = actor
        counts = {v:dict(round=row["场次"], match=m["id"], player=p["name"], seat=p["id"],
                         group=group, via=int(v), alive=0, changed=0, goal=0, first="",
                         vs_archive=0, frames=0) for v in (True,False)}
        for f in read_trace(folder/(p["id"]+".gz"), decode=loads):
            obs = {k:f[k] for k in INPUTS}
            plans = {k:signature(a.step(obs)) for k,a in actors.items()}
            for via, c in counts.items():
                c["frames"] += 1
                test, base = plans[via,group], plans[via,"dynamic"]
                c["vs_archive"] += test != signature(f["brain"])
                if f["self"]["dead"]:
                    continue
                c["alive"] += 1
                if test != base:
                    c["changed"] += 1
                    c["goal"] += test[0] != base[0]
                    c["first"] = c["first"] or f["tic"]
        snapshots = {k:a.snapshot() for k,a in actors.items()}
        result.extend(counts.values())
    return result


def write(name, rows):
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT/name).open("w", encoding="utf-8-sig", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    from argparse import ArgumentParser
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=12)
    args = parser.parse_args()
    ids = sorted({r["uid"] for r in catalog()})
    jobs = [(uid, g) for g in ["legacy", *GROUPS] for uid in ids]
    with ProcessPoolExecutor(args.workers) as pool:
        rows = []
        for job, result in zip(jobs, pool.map(replay, jobs)):
            print(job, sum(r["vs_archive"] for r in result if r["via"]), flush=True)
            rows.extend(result)
    write("replay.csv", rows)
