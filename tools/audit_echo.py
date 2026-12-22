"""Reproduce the first Echo divergence with a minimal subset of inherited intents."""
from mindtrace.arena import Arena
from mindtrace.brain import Brain, Config
from mindtrace.motives import KILL, CONTACT
from tools.audit_drives import HOME, catalog, INPUTS, loads, read_trace, signature, write


def case():
    row = next(r for r in catalog() if r["场次"]=="100" and r["选手"]=="回声")
    folder = HOME/row["编号"]
    m = loads((folder/"manifest.json").read_bytes())
    ids = {p["id"]:p["uid"] for p in m["players"]}
    i, person = next((i,p) for i,p in enumerate(m["players"]) if p["uid"] == row["uid"])
    rival = next(p["uid"] for p in m["players"] if p["name"] == "游隼")
    state = loads((folder/"before.json").read_bytes())[person["uid"]]
    arena = Arena(m["map"])
    actors = {}
    for via in (True, False):
        for clear in ((), (KILL,), (CONTACT,), (KILL,CONTACT)):
            keep = [x for x in state["intents"] if x["target"] != rival or x["kind"] not in clear]
            cfg = Config(**{**m["config"], "en_route":via})
            actors[via,clear] = Brain(person["traits"], arena, m["seed"]+71*i,
                config=cfg, identities=ids, v2=True, trace=True, match=m["id"],
                snapshot=dict(state, intents=keep))
    first = {}
    for f in read_trace(folder/(person["id"]+".gz"), decode=loads):
        obs = {k:f[k] for k in INPUTS}
        for key, brain in actors.items():
            plan = brain.step(obs)
            if signature(plan) != signature(f["brain"]):
                first.setdefault(key, f["tic"])
            if f["tic"] == 175:
                for o in plan["options"]:
                    yield dict(via=int(key[0]), removed="+".join(key[1]) or "无",
                               first_vs_archive=first.get(key, ""), order=o["order"],
                               plan=signature(o), score=o["score"], **{
                                   k:o["terms"].get("意图·"+k,0) for k in (KILL,CONTACT)})
        if f["tic"] == 175:
            return


if __name__ == "__main__":
    write("echo175.csv", list(case()))
