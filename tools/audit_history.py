"""Reset exactly one part of the archived pre-match snapshot, one match at a time."""
from concurrent.futures import ProcessPoolExecutor
from mindtrace.arena import Arena
from mindtrace.brain import Brain, Config
from tools.audit_drives import catalog, HOME, INPUTS, loads, read_trace, signature, write


def check(row):
    folder = HOME/row["编号"]
    m = loads((folder/"manifest.json").read_bytes())
    uid = row["uid"]
    saved = loads((folder/"before.json").read_bytes()).get(uid)
    ids = {p["id"]:p["uid"] for p in m["players"]}
    i, p = next((i,p) for i,p in enumerate(m["players"]) if p["uid"] == uid)
    arena = Arena(m["map"])
    brains = {}
    for mode, state in (("no_intents", dict(saved, intents=[]) if saved else None),
                        ("no_history", None)):
        brains[mode] = Brain(p["traits"], arena, m["seed"]+71*i, match=m["id"],
                             identities=ids, snapshot=state, config=Config(**m["config"]), v2=True)
    result = []
    for f in read_trace(folder/(p["id"]+".gz"),decode=loads):
        obs = {k:f[k] for k in INPUTS}
        old = signature(f["brain"])
        for mode, brain in brains.items():
            new = signature(brain.step(obs))
            if old != new:
                result.append(dict(round=row["场次"], match=m["id"], player=p["name"],
                                   seat=p["id"], tic=f["tic"], mode=mode, goal=int(old[0]!=new[0]),
                                   original=old, alternative=new))
    return result


if __name__ == "__main__":
    with ProcessPoolExecutor(10) as pool:
        write("history_changes.csv", [x for group in pool.map(check,catalog()) for x in group])
