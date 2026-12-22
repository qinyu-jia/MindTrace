"""Isolated match worker. Launch with python -m mindtrace.run."""
from __future__ import annotations

import argparse
import json
import platform
import tempfile
import time
from dataclasses import asdict
from datetime import datetime
from hashlib import sha256
from pathlib import Path

import psutil
import vizdoom as vz

from . import career
from .arena import Arena, MAPS
from .archive import save
from .participant import Participant
from .recording import Recording, revision
from .senses import player, truth_events
from .settings import DEFAULT, HOME, ROOT, STEP, new_id
from .simulation import Simulation


def rss(proc):
    total = 0
    for item in [proc, *proc.children(recursive=True)]:
        try:
            total += item.memory_info().rss
        except psutil.Error:
            pass
    return total


class EngineEvents:
    """Consume only new events from the host. A sequence gap belongs in the manifest."""
    def __init__(self, sim, anomalies):
        self.sim = sim
        self.anomalies = anomalies
        self.file = None
        self.last = None

    def poll(self):
        if not self.sim.custom:
            return []
        if self.file is None:
            if not self.sim.file.exists():
                return []
            self.file = self.sim.file.open(encoding="utf8")
        raw = []
        for line in self.file:
            e = json.loads(line)
            if self.last is not None and e["seq"] != self.last + 1:
                self.anomalies.append(f"seq {self.last} -> {e['seq']}")
            self.last = e["seq"]
            raw.append(e)
        return raw

    def close(self):
        if self.file:
            self.file.close()


def play(sim, actors, manifest, recording, folder):
    proc = psutil.Process()
    events = EngineEvents(sim, manifest["anomalies"])
    prev = [None] * len(actors)
    peak = 0
    frames = manifest["frames"]
    started = time.perf_counter()
    try:
        for index in range(frames):
            states = sim.states()
            tic = states[0].tic
            if index == 0:
                manifest["first_tic"] = tic
            if tic != manifest["first_tic"] + STEP * index:
                raise RuntimeError("游戏时间轴中断")
            world = [player(s, i, prev[i]) for i, s in enumerate(states)]
            if index == 0 and any(p["dead"] for p in world):
                manifest["anomalies"].append("开局已有选手死亡，不能作为公平选拔依据")
            if len({p["slot"] for p in world}) != len(actors):
                raise RuntimeError("客户端身份重复")
            truth = truth_events(events.poll(), world, prev, tic, sim.custom)
            recording.world(tic, world, truth)
            actions = []
            advance = index + 1 < frames
            for actor, state, me in zip(actors, states, world, strict=True):
                obs = actor.observe(state, me, world, truth)
                if actor.brain.learning:
                    obs["final"] = not advance
                plan, action, report = actor.decide(obs, STEP)
                actions.append(action)
                # Completed archives are published only after all advances succeeded.
                recording.record(obs, plan, action, report, state.screen_buffer, advance)
            prev = world
            if index % 35 == 0:
                peak = max(peak, rss(proc))
                save(folder / "progress.json", dict(progress=(index+1) / frames))
            if advance:
                sim.advance(actions, STEP)
        if sim.custom and events.last is None:
            raise RuntimeError("增强引擎没有输出事件，已停止，防止产生不完整档案")
        elapsed = time.perf_counter() - started
    finally:
        events.close()
    manifest.update(peak_rss=peak, compute=round(elapsed, 3),
                    tics_per_sec=round((frames-1) * STEP / elapsed, 1),
                    players=[actor.result(p) for actor, p in zip(actors, prev, strict=True)])


def run(spec, folder, *, video=True, trace=True, custom=True, replacement=None):
    started = time.perf_counter()
    folder = Path(folder).resolve()
    # An incomplete recording is evidence too. A retry needs a new folder.
    if any(p.name not in {"spec.json", "run.log"} for p in folder.iterdir()):
        raise FileExistsError(folder)
    with (folder / "started.json").open("x", encoding="utf8") as f:
        json.dump(dict(time=datetime.now().isoformat()), f)
    header, before = career.prepare(folder.parent, spec, replacement=replacement)
    seats = {f"P{i+1}": p["uid"] for i, p in enumerate(header["players"])}
    manifest = dict(**header, id=folder.name, created=datetime.now().astimezone().isoformat(),
                    schema=2, revision=revision(ROOT / "mindtrace"), python=platform.python_version(),
                    frames=round(header["seconds"] * 35 / STEP), step=STEP, tic_rate=35,
                    fps=35 / STEP, width=400, height=300, version=vz.__version__,
                    video=video, trace=trace, check_progress=True, rocket_guard=True, anomalies=[])
    arena = Arena(header["map"])
    save(folder / "before.json", before)
    actors = [Participant(arena, manifest, i, seats, before, trace) for i in range(len(seats))]
    manifest["config"] = asdict(actors[0].brain.cfg)
    save(folder / "arena.json", dict(walls=arena.walls, points=arena.points, blocks=arena.blocks))
    arena.build(folder / "arena.wad")
    wad = (folder / "arena.wad").read_bytes()
    manifest["map_sha256"] = sha256(wad).hexdigest()
    save(folder / "progress.json", dict(progress=0))
    with tempfile.TemporaryDirectory(prefix="mt") as tmp:
        local = Path(tmp)
        (local / "arena.wad").write_bytes(wad)
        v3 = header["model"] != "v2"
        with Simulation(local, len(seats), header["seed"], custom=custom, distinct=True, v3=v3) as sim:
            manifest.update(engine=f"ViZDoom {vz.__version__} · " + ("MT" if sim.custom else "标准"),
                            enhanced=sim.custom, distinct_starts=sim.distinct)
            if sim.custom:
                manifest["engine_sha256"] = sha256(sim.executable.read_bytes()).hexdigest()
                if v3:
                    manifest["engine"] += " V3"
            with Recording(folder, seats, trace=trace, video=video) as recording:
                play(sim, actors, manifest, recording, folder)
    manifest["elapsed"] = round(time.perf_counter() - started, 3)
    save(folder / "progress.json", dict(progress=1))
    career.publish(folder, manifest, {a.uid: a.brain.snapshot() for a in actors})
    return manifest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--folder")
    ap.add_argument("--seconds", type=int)
    ap.add_argument("--seed", type=int)
    ap.add_argument("--map", choices=MAPS)
    ap.add_argument("--model", choices=career.MODELS)
    ap.add_argument("--career", help="new 或已有生涯编号")
    ap.add_argument("--standard", action="store_true")
    ap.add_argument("--no-video", action="store_true")
    ap.add_argument("--no-trace", action="store_true")
    args = ap.parse_args()
    folder = Path(args.folder) if args.folder else HOME / new_id()
    if not args.folder:
        folder.mkdir(parents=True)
    spec = career.read(folder / "spec.json") if args.folder else DEFAULT.copy()
    for key in ("seed", "seconds", "map", "career", "model"):
        if getattr(args, key) is not None:
            spec[key] = getattr(args, key)
    if args.career and args.career != "new":
        last = career.latest(folder.parent, args.career)
        spec.update(players=career.roster(last), previous=last["id"])
    print(folder, flush=True)
    if not args.folder:
        save(folder / "spec.json", spec)
    result = run(spec, folder, video=not args.no_video, trace=not args.no_trace, custom=not args.standard)
    print(result["elapsed"], result["tics_per_sec"], [p["frags"] for p in result["players"]])
    if result["career"]:
        print("career", result["career"], result["round"])


if __name__ == "__main__":
    main()
