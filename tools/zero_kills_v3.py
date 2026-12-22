"""Read-only comparison of engagement and killing in recorded, kill-less rounds.

Re-evaluate each engagement separately with only its prior drive replaced.
No changed value is carried forward into the next experience or choice.
"""
import csv
from math import isclose
from pathlib import Path

from mindtrace.growth import evaluate


BASE = Path(__file__).resolve().parents[1] / "experiments" / "v3-live"
BIRTH = {"v3-0": 0., "v3-15": .15}


def rows(folder, table):
    with (folder / "report" / (table + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def write(folder, name, data):
    with (folder / (name + ".csv")).open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)


def compare(folder):
    selected = {}
    for r in rows(folder, "rounds"):
        # Frags include penalties for suicides. Count direct kill notifications.
        if r["model"] not in BIRTH or int(r["kill"]) or int(r["deaths"]) < 1:
            continue
        key = r["match"], r["uid"]
        if key in selected:
            raise ValueError(key)
        selected[key] = {k: r[k] for k in
                         ("career", "model", "round", "match", "seat", "name", "uid", "kill", "frags", "deaths")}
    events = []
    for r in rows(folder, "episodes"):
        key = r["match"], r["uid"]
        if key not in selected or r["kind"] != "交战" or not r["R"]:
            continue
        args = [float(r[k]) for k in ("R", "E", "I", "C")]
        actual = evaluate(float(r["before"]), *args, policy=r["policy"])
        for k in ("score", "after"):
            if not isclose(actual[k], float(r[k]), rel_tol=1e-12, abs_tol=1e-14):
                raise ValueError((key, r["tic"], k))
        prior = BIRTH[r["model"]]
        alt = evaluate(prior, *args, policy=r["policy"])
        events.append({**selected[key], **{k: r[k] for k in (
            "policy", "tic", "episode", "reason", "R", "E", "I", "C", "before", "score", "after")},
            "test_prior": prior, "test_score": alt["score"], "test_after": alt["after"],
            "test_clipped": alt["clipped"], "opposite_score": actual["score"] * alt["score"] < 0})
    for r in rows(folder, "drives"):
        key = r["match"], r["uid"]
        if key in selected and r["kind"] in ("交战", "杀戮"):
            selected[key][r["kind"]] = float(r["final"]) - float(r["initial"])
    people = list(selected.values())
    if not people or not events:
        raise ValueError("No matching V3 observations")
    print(folder.name, "rounds, engagement up, down, up with killing down:",
          len(people), sum(r["交战"] > 0 for r in people), sum(r["交战"] < 0 for r in people),
          sum(r["交战"] > 0 and r["杀戮"] < 0 for r in people))
    flips = [e for e in events if e["opposite_score"]]
    print("evaluations, opposite, positive in observed, clipped alternative among opposite:",
          len(events), len(flips), sum(float(e["score"]) > 0 for e in flips),
          sum(e["test_clipped"] for e in flips))
    write(folder, "zero-kill-rounds", people)
    write(folder, "zero-kill-engagements", events)


if __name__ == "__main__":
    for cohort in (BASE, BASE / "revision"):
        compare(cohort)
