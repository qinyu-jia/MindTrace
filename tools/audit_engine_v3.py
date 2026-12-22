"""Read-only V3 observer audit. Never import the live perception or learning code.

python -m tools.audit_engine_v3 --career <hex> [--home matches] [--output report.json]
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from mindtrace.archive import read_trace
from mindtrace.career import latest, read
from mindtrace.settings import HOME

try:
    from orjson import loads
except ImportError:
    from json import loads


class Audit:
    """One match. Aggregate only across the same ordered pair of lives."""

    def __init__(self):
        self.stats = Counter()
        self.errors = Counter()
        self.examples = {}
        self.tic = self.sequence = 0
        self.previous = {}
        self.credit = Counter()
        self.fired = set()

    def fail(self, reason, who=None):
        self.errors[reason] += 1
        self.examples.setdefault(reason, dict(tic=self.tic, player=who))

    def sample(self, observer, views):
        self.tic = observer["tic"]
        world = {p["id"]:p for p in observer["world"]}
        seats = {p["slot"]:p["id"] for p in world.values()}
        visible = {k:{p["id"] for p in v["visible"] if p["kind"]=="enemy"}
                   for k,v in views.items()}
        expected = defaultdict(list)
        hurts = defaultdict(list)
        damage = defaultdict(list)
        shots = Counter()
        last_hit = {}
        seen_dead = {k for k,p in self.previous.items()
                     if p["dead"] and p["life"]==world[k]["life"]}
        self.stats["frames"] += 1
        for e in observer["truth"]:
            if "raw" not in e:
                if e["type"] != "respawn":
                    self.fail("missing_engine_event", e.get("target"))
                continue
            raw = e["raw"]
            kind, tic = raw["kind"], raw["tic"]
            a, v = seats.get(raw["actor"]), seats.get(raw["target"])
            if (a,v,kind,tic,raw["amount"]) != (e["actor"],e["target"],e["type"],e["tic"],e["amount"]):
                self.fail("raw_mapping", a)
            if raw["seq"] != self.sequence+1:
                self.fail("event_sequence")
            self.sequence = raw["seq"]
            self.stats["engine_"+kind] += 1
            self.stats["event_lag_"+str(self.tic-tic)] += 1
            if tic > self.tic:
                self.fail("future_event", a)
            if kind == "shot":
                if a is None:
                    self.fail("unmapped_shot")
                    continue
                self.fired.add((a,world[a]["life"]))
                shots[a] += 1
                expected[a].append(("shot",tic,None,0,None,None))
            if kind not in ("damage","death") or not v:
                continue
            pair = (a,world[a]["life"],v,world[v]["life"]) if a else None
            if kind == "damage":
                hp, amount = raw["effective"], raw["amount"]
                damage[v].append((amount,hp))
                last_hit[v] = (a,tic,hp)
                if type(hp) is not int or not -1 <= hp <= amount:
                    self.fail("invalid_effective", v)
                if raw.get("splash"):
                    self.stats["splash"] += 1
                permitted = a if a in visible[v] and not raw.get("splash") and raw.get("origin_valid") else None
                hurts[v].append((tic,amount,permitted))
                if not a or a==v:
                    self.stats["self_or_environment"] += 1
                    continue
                projectile = bool(raw.get("splash") or raw.get("dx") or raw.get("dy"))
                previous_life = projectile and (a,world[a]["life"]) not in self.fired
                if hp < 0:
                    self.stats["missing_effective"] += 1
                    if a in seen_dead:
                        self.stats["posthumous_hits"] += 1
                    elif previous_life:
                        self.stats["projectile_before_first_shot"] += 1
                else:
                    if a in seen_dead or previous_life:
                        self.fail("cross_life_credit", a)
                    self.credit[pair] += hp
                    if amount > hp:
                        self.stats["overkill_hits"] += 1
                        self.stats["excess_hp_excluded"] += amount-hp
                name = v if v in visible[a] else None
                self.stats["named_hits" if name else "anonymous_hits"] += 1
                expected[a].append(("hit",tic,name,amount,hp if name and hp>=0 else None,None))
            elif kind == "death":
                seen_dead.add(v)
                if not a or a==v:
                    continue
                total = raw["contribution"]
                self.stats["kills"] += 1
                previous = last_hit.get(v)
                fatal = previous and previous[:2] == (a,tic) and previous[2] > 0
                if total == -1:
                    self.stats["unattributed_kills"] += 1
                    if fatal:
                        self.fail("missing_receipt_with_fatal_evidence", a)
                else:
                    self.stats["receipts"] += 1
                    if type(total) is not int or total != self.credit[pair] or not fatal:
                        self.fail("life_credit", a)
                    if any(pa==a and pv==v and (pa,la,pv,lv)!=pair and n
                           for (pa,la,pv,lv),n in self.credit.items()):
                        self.stats["receipts_with_older_damage_excluded"] += 1
                    if total > 100:
                        self.stats["credit_above_100"] += 1
                expected[a].append(("kill",tic,v,0,None,total if total>=0 else None))
        for k, p in world.items():
            view = views[k]
            if view["tic"]!=self.tic or view["self"]!=p:
                self.fail("misaligned_view", k)
            self.check_private(k, view, expected[k], hurts[k])
            self.check_state(k, p, damage[k], shots[k])
        self.previous = world

    def check_private(self, k, view, expected, hurts):
        actual = []
        pain = []
        self.stats["player_frames"] += 1
        self.stats["submitted_attack"] += bool(view["submitted"] and view["action"][0])
        for e in view["events"]:
            t, target = e["type"], e.get("source")
            if set(e) - {"type","tic","name","yaw","amount","source","strength","effective","contribution"}:
                self.fail("unexpected_private_fields", k)
            if "effective" in e and (t!="hit" or not target or type(e["effective"]) is not int):
                self.fail("unlicensed_effective", k)
            if "contribution" in e and (t!="kill" or not target or type(e["contribution"]) is not int):
                self.fail("unlicensed_contribution", k)
            if t=="hurt":
                pain.append((e["tic"],e["amount"],target))
            if t=="sound" and target:
                self.fail("unknown_source_disclosed", k)
            if t in ("shot","hit","kill"):
                if e.get("yaw") is not None or e.get("strength"):
                    self.fail("feedback_leaks_position", k)
                actual.append((t,e["tic"],target,e["amount"],e.get("effective"),e.get("contribution")))
        if actual != expected:
            self.fail("private_feedback_mismatch", k)
        if len(pain) != len(hurts):
            self.fail("hurt_count_mismatch", k)
        for received, permitted in zip(pain, hurts):
            # Missing direction may legitimately hide an otherwise visible attacker.
            if received[:2] != permitted[:2] or (received[2] and received[2] != permitted[2]):
                self.fail("hurt_source_or_amount", k)

    def check_state(self, k, player, damage, shots):
        """Independent HP and ammo checks. Stock arenas use one ammo unit per discharge."""
        old = self.previous.get(k)
        if not old or old["life"] != player["life"]:
            self.stats["respawns"] += bool(old)
            self.stats["shots_no_ammo_comparison"] += shots
            return
        if (old["weapon"]==player["weapon"] and player["weapon"] in (2,3,4,5)
                and min(old["ammo"], player["ammo"]) >= 0):
            spent = max(old["ammo"]-player["ammo"], 0)
            if spent > shots:
                self.fail("ammo_drop_without_shot", k)
            self.stats["shots_confirmed_by_ammo"] += min(spent,shots)
            # Same-tick resupply can conceal an actual shot.
            self.stats["shots_no_ammo_comparison"] += max(shots-spent,0)
        else:
            self.stats["shots_no_ammo_comparison"] += shots
        if not damage:
            if player["hp"] < old["hp"]:
                self.fail("hp_drop_without_damage", k)
            return
        if any(hp<0 for _,hp in damage):
            self.stats["hp_intervals_without_credit"] += 1
            return
        loss = old["hp"]-player["hp"]
        total = sum(hp for _,hp in damage)
        if loss < total:
            self.stats["hp_intervals_possible_healing"] += 1
        elif loss > total:
            self.fail("unexplained_hp_loss", k)
        else:
            self.stats["hp_intervals_confirmed"] += 1
            remaining = old["hp"]
            for amount,hp in damage:
                if hp != min(remaining, amount):
                    self.fail("overkill_or_split", k)
                remaining -= hp


def inspect(home, manifest):
    folder = home / manifest["id"]
    if not manifest["trace"] or not manifest.get("model","").startswith("v3"):
        raise ValueError(f"{folder.name} 需要 V3 完整轨迹")
    seats = [p["id"] for p in manifest["players"]]
    streams = [read_trace(folder/(name+".gz"), decode=loads) for name in ["observer", *seats]]
    audit = Audit()
    for obs, *views in zip(*streams, strict=True):
        audit.sample(obs, dict(zip(seats, views, strict=True)))
    if audit.stats["frames"] != manifest["frames"]:
        audit.fail("incomplete_frames")
    return dict(match=folder.name, round=manifest["round"], engine=manifest["engine_sha256"],
                counts=audit.stats, errors=audit.errors, examples=audit.examples)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=HOME)
    parser.add_argument("--career", required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--through", type=int, help="Stop at this completed round (inclusive)")
    args = parser.parse_args()
    head = latest(args.home, args.career)
    ledger = args.home/".careers"/args.career
    rounds = []
    totals, errors = Counter(), Counter()
    end = head["round"] if args.through is None else args.through
    if not 1 <= end <= head["round"]:
        parser.error("--through must name a completed round")
    for index in range(1,end+1):
        row = inspect(args.home, read(ledger/f"{index:08d}.json"))
        rounds.append(row)
        totals.update(row["counts"])
        errors.update(row["errors"])
    summary = dict(career=args.career, rounds=len(rounds), counts=totals, errors=errors)
    if args.output:
        args.output.write_text(json.dumps(dict(**summary, matches=rounds), ensure_ascii=False, indent=2),
                               encoding="utf8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
