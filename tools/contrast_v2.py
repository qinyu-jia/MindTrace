"""Replay frozen personal inputs with one changed trait. Does not simulate a new match."""
from argparse import ArgumentParser
from itertools import groupby
import json
from pathlib import Path

from mindtrace.arena import Arena
from mindtrace.brain import Brain, Config
from mindtrace.replay import frames, load
from mindtrace.settings import KEYS
from tools.verify_v2 import INPUTS, compare


def describe(plan):
    return [plan[k] for k in ("goal", "tactic", "focus", "target", "fire")]


def first_pair(plan):
    return [{k:x[k] for k in ("tactic", "focus", "order", "score", "terms")}
            for x in plan["options"][:2]]


def immediate(option, precise):
    value = sum(n for term,n in option["terms"].items() if not term.startswith("意图·"))
    return value if precise else round(value, 1)


def contrast(folder, trait, value):
    if not 0 <= value <= 1:
        raise ValueError("性格参数必须在 0 到 1 之间")
    match = load(folder / "manifest.json")
    initial = load(folder / "before.json")
    arena = Arena(match["map"])
    identities = {p["id"]: p["uid"] for p in match["players"]}
    rows = {}
    for i, p in enumerate(match["players"]):
        args = dict(match=match["id"], config=Config(**match["config"]), v2=True, trace=True,
                    snapshot=initial.get(p["uid"]), identities=identities)
        traits = p["traits"]
        brain = Brain(dict(traits, **{trait:value}), arena, match["seed"]+71*i, **args)
        original = Brain(traits, arena, match["seed"]+71*i, **args)
        drives, first, changed, reorder = [], None, 0, 0
        for row in frames(folder, p["id"]):
            obs = {k:row[k] for k in INPUTS}
            a, b = row["brain"], brain.step(obs)
            compare(original.step(obs), a, f"{folder}/{p['id']}/{row['tic']}")
            drives.append(a["drives"])
            if describe(a) != describe(b):
                if first is None:
                    first = dict(tic=row["tic"], old=describe(a), other=describe(b),
                                 old_pair=first_pair(a), other_pair=first_pair(b),
                                 same_drives=a["drives"] == b["drives"])
                changed += 1
            if a["options"]:
                precise = args["config"].precise_scores
                best = max(a["options"], key=lambda x:(immediate(x, precise), -x["order"]))
                reorder += int(best["order"] != a["options"][0]["order"])
        stats = {}
        for k in drives[0]:
            vals = [d[k] for d in drives]
            # Diagnostic window only. Constant includes periods with no applicable event.
            runs = [len(list(run)) for _, run in groupby(vals)]
            stats[k] = dict(low=min(vals), high=max(vals), last=vals[-1],
                            longest_unchanged=max(runs), near_boundary=sum(x<.05 or x>.95 for x in vals))
        rows[p["id"]] = dict(name=p["name"], baseline=traits[trait], changed=changed,
                             first=first, reranked_without_intent_terms=reorder, observed=stats)
    return dict(id=match["id"], trait=trait, value=value, seats=rows)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--trait", choices=KEYS, default="courage")
    parser.add_argument("--value", type=float, default=.5)
    args = parser.parse_args()
    print(json.dumps(contrast(args.folder,args.trait,args.value), ensure_ascii=False, indent=2))
