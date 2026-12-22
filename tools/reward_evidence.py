"""Read-only evidence audit. Never feed observer labels to a participant."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from statistics import mean
from tools.audit_drives import HOME, catalog, loads, read_trace
from tools.audit_rewards import save


def audit(match):
    folder = HOME/match
    count = Counter()
    rows = []
    # Information available to the individual, up to but excluding the decision
    # made after each kill. A one-second window is diagnostic, not attribution.
    private = {}
    for p in loads((folder/"manifest.json").read_bytes())["players"]:
        seat = p["id"]
        past = []
        for f in read_trace(folder/(seat+".gz"),decode=loads):
            t = f["tic"]
            past = [x for x in past if t-x[0]<=35 and x[1]==f["self"]["life"]]
            for e in f["events"]:
                if e["type"]=="hit":
                    count["hit"] += 1
                    count["known"] += bool(e["source"])
                if e["type"]!="kill":
                    continue
                target = e["source"]
                samples = [x for x in past if x[2]==target]
                private[seat,target,e["tic"]] = dict(
                    sample=t, prior_target_frames=len(samples),
                    submitted_fire=sum(x[3] for x in samples),
                    mean_support=mean(x[4] for x in samples) if samples else 0.,
                    previous_intent=any(i["kind"]=="杀戮" and i["target"]==target
                                        for i in past[-1][5]) if past else False,
                    same_tick_known=any(h["type"]=="hit" and h["source"]==target
                                        and h["tic"]==e["tic"] for h in f["events"]))
            b = f["brain"]
            if b["options"] and f["submitted"]:
                w = b["options"][0]
                strength = next((s["strength"] for s in w["support"]
                                 if s["kind"]=="杀戮" and s["target"]==w["focus"]),0.)
                past.append((t,f["self"]["life"],w["focus"],int(f["action"][0]),strength,b["intents"]))
    prev = {}
    for f in read_trace(folder/"observer.gz", decode=loads):
        current = {m["id"]:m for m in f["world"]}
        for e in f["truth"]:
            victim, actor = e["target"],e["actor"]
            if e["type"]!="death" or not actor or actor==victim:
                continue
            key = actor,victim,e["tic"]
            if key not in private:
                count["unmatched"] += 1
                continue
            data = private.pop(key)
            hits = [h for h in f["truth"] if h["type"]=="damage" and h["target"]==victim]
            old = prev.get(victim)
            single = (old and not old["dead"] and current[victim]["dead"]
                      and old["life"]==current[victim]["life"] and len(hits)==1
                      and hits[0]["actor"]==actor and hits[0]["tic"]==e["tic"])
            # A discrepancy flag, not a reconstructed exact effective damage.
            rows.append(dict(match=match,tic=e["tic"],actor=actor,victim=victim,**data,
                             single=int(bool(single)),prev_hp=old["hp"] if single else "",
                             raw=hits[0]["amount"] if single else "",
                             exceeds_prev_hp=int(hits[0]["amount"]>old["hp"]) if single else ""))
        prev = current
    count["private_only"] = len(private)
    return rows, count


if __name__=="__main__":
    with ProcessPoolExecutor(8) as pool:
        results = list(pool.map(audit,dict.fromkeys(r["编号"] for r in catalog())))
    save("observer_kills.csv",[row for rows,_ in results for row in rows])
    save("coverage.csv",[dict(sum((c for _,c in results),Counter()))])
