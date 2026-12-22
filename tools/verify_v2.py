"""Audit real archived observations, executable commands and cross-game provenance.

Never rewrites the source, advances the simulation or feeds observer truth to a brain.
Use python -X utf8 -m tools.verify_v2 <match directory> [...]
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
from pathlib import Path

from PIL import Image

from mindtrace import career
from mindtrace.arena import Arena
from mindtrace.brain import Brain, Config
from mindtrace.body import Body
from mindtrace.senses import AbsenceTracker
from mindtrace.replay import frames, offsets, decode_packet
from tools.audit import check

INPUTS = ("tic", "self", "visible", "events", "gone", "feedback")


def compare(actual, saved, path):
    if actual == saved:
        return
    if type(actual) is float and type(saved) is float and abs(actual-saved) < 1e-9:
        return
    if isinstance(actual, dict) and isinstance(saved, dict) and actual.keys() == saved.keys():
        for key in actual:
            compare(actual[key], saved[key], f"{path}/{key}")
        return
    if isinstance(actual, (list, tuple)) and isinstance(saved, list) and len(actual) == len(saved):
        for i, (x,y) in enumerate(zip(actual,saved)):
            compare(x, y, f"{path}/{i}")
        return
    raise AssertionError(f"{path}: {str(actual)[:120]} != {str(saved)[:120]}")


def verify(folder, addresses):
    m = career.read(folder / "manifest.json")
    assert m.get("schema") == 2 and m["trace"] and not m["anomalies"]
    initial = career.read(folder / "before.json")
    final = career.read(folder / "after.json")
    if m["previous"]:
        previous = career.read(folder.parent / m["previous"] / "after.json")
        assert initial == {p["uid"]:previous[p["uid"]] for p in m["players"] if p["uid"] in previous}
    else:
        assert not initial
    arena = Arena(m["map"])
    identities = {p["id"]:p["uid"] for p in m["players"]}
    counts = Counter()
    with redirect_stdout(StringIO()) as output:
        check(folder, decode=decode_packet)
    for index, p in enumerate(m["players"]):
        seat, uid = p["id"], p["uid"]
        options = dict(match=m["id"], identities=identities, config=Config(**m["config"]),
                       v2=True, snapshot=initial.get(uid))
        on, off = (Brain(p["traits"], arena, m["seed"]+71*index, trace=enabled, **options)
                   for enabled in (True, False))
        body = Body(arena, v2=True, check_progress=m.get("check_progress", False),
                    rocket_guard=m.get("rocket_guard", False))
        absence = AbsenceTracker(options["config"].absence_samples)
        if m["video"]:
            bounds = offsets(folder, seat)
            assert bounds[0] == 0
            with (folder / f"{seat}.jpgs").open("rb") as data:
                for a,b in zip(bounds,bounds[1:]):
                    assert b>a
                    with Image.open(BytesIO(data.read(b-a))) as image:
                        image.load()
                        assert image.size == (m["width"],m["height"])
                        counts["jpeg"] += 1

        for j,row in enumerate(frames(folder,seat,decode=decode_packet)):
            obs = {k:row[k] for k in INPUTS}
            if on.learning:
                obs["final"] = row["final"]
                assert obs["final"] == (j == m["frames"] - 1)
            where = f"{folder.name}/{seat}/{row['tic']}"
            if "absence_samples" in m["config"]:
                gone, counts_now = absence.observe(on.memory, obs["visible"], obs["self"], arena)
                assert (gone, counts_now) == (row["gone"], row["absence"]), where
            assert row["submitted"] == (j < m["frames"] - 1), where
            compare(body.feedback(obs["self"]), obs["feedback"], where + "/feedback")
            plan = on.step(obs)
            compare(plan, row["brain"], where + "/plan")
            for k,v in off.step(obs).items():
                compare(v, plan[k], where + "/off/" + k)
            assert on.snapshot() == off.snapshot(), where
            action, report = body.execute(obs, plan, m["step"])
            compare(report, row["body"], where + "/body")
            compare(action, row["action"], where + "/action")
            if on.learning and row["submitted"]:
                for brain in (on, off):
                    brain.commit(action, report)
            counts["frames"] += 1
            counts["starts_dead"] += int(j == 0 and row["self"]["dead"])
            counts["blocked_fire"] += int(plan["fire"] and not action[0])
            counts["parallel"] += int(plan["fire"] and bool(plan["destination"]))
            assert all(0 <= d <= 1 for d in plan["drives"].values())
            for i, e in enumerate(plan["journal"]):
                assert e["order"] == i, where
                if e.get("event") is not None:
                    assert 0 <= e["event"] < len(obs["events"]), where
                if e["text"].startswith("认出旧对手"):
                    assert e["id"] in ([v["id"] for v in obs["visible"]] +
                                       [v["source"] for v in obs["events"]]), where
                    counts["recognitions"] += 1
            choices = plan["options"]
            assert choices == sorted(choices, key=lambda v:(-v["score"], v["order"])), where
            counts["candidates"] += len(choices)
            episodes = plan.get("episodes", [])
            counts["episodes"] += len(episodes)
            provenance = [*plan["drive_sources"].values()]
            provenance.extend(e['source'] for e in plan['journal'] if e.get('source'))
            for ep in episodes:
                provenance.extend((ep['start'], ep['end']))
            for v in [*choices, *episodes, dict(refs=provenance)]:
                for ref in v["refs"]:
                    target = (ref["match"], ref["player"], ref["tic"])
                    if ref["match"] == m["id"]:
                        assert ref["player"] == seat and ref["tic"] <= row["tic"], where
                    else:
                        counts["cross_refs"] += 1
                    if target in addresses:
                        seen_uid, life, event_count, *details = addresses[target]
                        assert (uid, ref["life"]) == (seen_uid, life), (where, ref)
                        if "event" in ref:
                            assert 0 <= ref["event"] < event_count
                            if details and 'event_tic' in ref:
                                assert details[0][ref['event']] == ref['event_tic']
                        if "episode" in ref and details:
                            assert 0 <= ref["episode"] < details[1], (where,ref)
                            counts["episode_refs"] += 1
                    else:
                        counts["unresolved"] += 1
                    counts["references"] += 1
        compare(on.snapshot(), final[uid], f"{folder.name}/{uid}/after")
    return dict(id=m["id"], alignment=output.getvalue().splitlines()[-1], counts=counts,
                names={p["name"]:p["id"] for p in m["players"]},
                final={p["name"]:{k:round(v,4) for k,v in final[p["uid"]]["drives"].items()}
                       for p in m["players"]})


def audit_all(folders):
    # Source existence is checked against the actual life and stable UID in
    # every included archive, never a coincidentally equal seat or name.
    addresses = {}
    for folder in folders:
        for p in career.read(folder / "manifest.json")["players"]:
            for r in frames(folder,p["id"]):
                addresses[folder.name,p["id"],r["tic"]] = p["uid"],r["self"]["life"],len(r["events"])
    return [verify(f, addresses) for f in folders]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+")
    results = audit_all(parser.parse_args().folders)
    print(json.dumps(results, ensure_ascii=False, indent=2))
    if any(r["counts"]["unresolved"] for r in results):
        raise SystemExit("有未包含或失效的跨局引用，请检查所选目录")
