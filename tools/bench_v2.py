"""Repeated real-engine measurements. Run in WSL from the project root."""
import argparse
from statistics import median
import subprocess
import sys
import time

from mindtrace.archive import save
from mindtrace.career import read
from mindtrace.replay import stream
from mindtrace.settings import DEFAULT, HOME, new_id


def trial(mode, seed, seconds, output):
    folder = output / new_id()
    folder.mkdir(parents=True)
    save(folder / "spec.json", dict(DEFAULT, seed=seed, seconds=seconds))
    flags = {"off":["--no-video","--no-trace"], "trace":["--no-video"], "full":[]}
    with (folder / "run.log").open("wb") as log:
        subprocess.run([sys.executable, "-m", "mindtrace.run", "--folder", str(folder), *flags[mode]],
                       stdout=log, stderr=subprocess.STDOUT, check=True, timeout=240)
    m = read(folder / "manifest.json")
    if not m["enhanced"] or m["anomalies"]:
        raise ValueError(m)
    def size(extension):
        return sum(n for f,n in m["files"].items() if f.endswith(extension))
    row = dict(mode=mode, seed=seed, id=m["id"], throughput=m["tics_per_sec"], elapsed=m["elapsed"],
               peak_mib=round(m["peak_rss"]/2**20,1), trace=size(".gz"), images=size(".jpgs"),
               frames=m["frames"], frags=[p["frags"] for p in m["players"]], revision=m["revision"])
    if m["trace"]:
        t = time.perf_counter()
        packet = stream(folder, "P1")
        row.update(stream_ms=round((time.perf_counter()-t)*1000,2), packet_bytes=len(packet))
    return row


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=int, default=22)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    work = HOME / ".bench" / new_id()
    modes = ["off","trace","full"]
    trials = []
    for i in range(args.repeats):
        for j in range(3):
            record = trial(modes[(i+j)%3], 42+i, args.seconds, work)
            trials.append(record)
            save(work / "trials.json", trials)
            print(record, flush=True)
    summary = {mode:{k:median(r[k] for r in trials if r["mode"]==mode)
                     for k in ("throughput","peak_mib","trace","images","elapsed")} for mode in modes}
    out = dict(folder=work.name, seconds=args.seconds, trials=trials, medians=summary)
    save(work / "summary.json", out)
    print(work, summary)
