"""A career is an append-only series of completed matches.

The round file is a hard link to the complete manifest. Publishing it with link()
is the single commit point, including for workers on different sides of WSL.
No worker can overwrite another worker's generation with a stale snapshot.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from uuid import uuid4

from .archive import save
from .growth import POLICY, PAIRED

MODELS = ("v2", "v3-0", "v3-15")


def model_for(spec, previous=None):
    current = previous.get("model", "v2") if previous else "v2"
    choice = spec.get("model", current)
    if choice not in MODELS or (previous and choice != current):
        raise ValueError("模型无效，续局必须延用原生涯模型")
    return choice


def load(path):
    return Path(path).read_text(encoding="utf8").lstrip("\ufeff")


def read(path):
    return json.loads(load(path))


def identity():
    return uuid4().hex[:16]


def _directory(home, career):
    if not isinstance(career, str) or not re.fullmatch("[0-9a-f]{16}", career):
        raise ValueError("生涯编号无效")
    return home / ".careers" / career


def _rounds(home, career):
    return sorted(_directory(home, career).glob("[0-9]*.json"))


def latest(home, career):
    rounds = _rounds(home, career)
    if not rounds:
        raise ValueError("找不到这段生涯的已完成比赛")
    return read(rounds[-1])


def roster(manifest):
    return [{k: p[k] for k in ("uid", "name", "traits")} for p in manifest["players"]]


def careers(home):
    result = []
    for directory in (home / ".careers").glob("*"):
        try:
            history = [read(path) for path in _rounds(home, directory.name)]
            if history:
                last = history[-1]
                result.append(dict(id=directory.name, name=last["career_name"],
                                   model=last.get("model", "v2"),
                                   growth=last.get("config", {}).get("growth"),
                                   round=last["round"], players=roster(last),
                                   matches=[m["id"] for m in history]))
        except (OSError, KeyError, ValueError):
            # One malformed old record should not make other careers unavailable.
            continue
    return sorted(result, key=lambda item: item["matches"][-1], reverse=True)


def resolve_players(previous, requested):
    """The client chooses seat order only. The ledger owns existing identities."""
    known = {p["uid"]: p for p in roster(previous)}
    order = [p.get("uid") if isinstance(p, dict) else None for p in requested]
    if not all(isinstance(key, str) for key in order) or sorted(order) != sorted(known):
        raise ValueError("请按当前生涯名单选择每位选手一次")
    return [known[uid] for uid in order]


def prepare(home, spec, *, replacement=None):
    """Return a fresh manifest header and detached pre-match snapshots."""
    key = spec.get("career")
    header = {k: spec[k] for k in ("map", "seed", "seconds")}
    if key in (None, "new"):
        header["model"] = model_for(spec)
        if header["model"] != "v2":
            header["growth"] = POLICY
        roles = [dict(name=p["name"], traits=p["traits"].copy(), uid=identity())
                 for p in spec["players"]]
        new = key == "new"
        header.update(players=roles, career=identity() if new else None,
                      career_name=(spec.get("career_name") or f"{roles[0]['name']}的生涯") if new else "",
                      round=1 if new else None, previous=None)
        return header, {}

    last = latest(home, key)
    header["model"] = model_for(spec, last)
    if header["model"] != "v2":
        growth = last["config"]["growth"]
        if growth not in (PAIRED, POLICY):
            raise ValueError("试跑版本只供回放，不能混入正式研究生涯")
        header["growth"] = growth
    if spec.get("previous", last["id"]) != last["id"]:
        raise ValueError("生涯已前进，请刷新名单")
    roles = resolve_players(last, spec["players"])
    historical = read(home / last["id"] / "after.json")
    if set(historical) != {r["uid"] for r in roles}:
        raise ValueError("上一场心智与名单不符")
    if replacement is not None:
        if header["model"] != "v2":
            raise ValueError("研究生涯不淘汰选手")
        # Only the offline experiment can run selection. Public requests cannot
        # inject minds or silently change a continuing individual's traits.
        roles, event = replacement(last, roles, spec["seed"])
        header["selection"] = event
    header.update(players=roles, career=key, career_name=last["career_name"],
                  round=last["round"] + 1, previous=last["id"])
    return header, {r["uid"]: historical[r["uid"]] for r in roles if r["uid"] in historical}


def publish(folder, manifest, minds):
    """All trace files must already be closed. A failed round never advances the head."""
    if set(minds) != {p["uid"] for p in manifest["players"]}:
        raise ValueError("心智快照不完整")
    save(folder / "after.json", minds)
    manifest["files"] = {p.name: p.stat().st_size for p in folder.iterdir()
                         if p.is_file() and p.name != "run.log"}
    key = manifest.get("career")
    if not key:
        save(folder / "manifest.json", manifest)
        return
    ledger = _directory(folder.parent, key)
    ledger.mkdir(parents=True, exist_ok=True)
    slot = ledger / f"{manifest['round']:08d}.json"
    staged = folder / "completed.json"
    save(staged, manifest)
    try:
        os.link(staged, slot)
    except FileExistsError as exc:
        raise ValueError("该轮已由另一场比赛结算，此次未写入生涯") from exc
    os.replace(staged, folder / "manifest.json")


def recover(home):
    """Repair a missing public name only for a previously committed round."""
    for pending in home.glob("*/completed.json"):
        try:
            m = read(pending)
            slot = _directory(home, m["career"]) / f"{m['round']:08d}.json"
            if pending.samefile(slot):
                os.link(slot, pending.with_name("manifest.json"))
        except (OSError, KeyError, TypeError, ValueError):
            continue
