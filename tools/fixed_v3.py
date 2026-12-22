"""Shadow careers on a locked sensory stream. No alternate movement is simulated.

Lock all four drives at their initial values for the entire alternative career.
Keep the pulse, recognition, memory and normal decay mechanisms. An archived
observation can become incoherent after an alternate action; report the first
disagreement and the subsequent fixed-input comparison separately.
"""
import argparse
import csv
from concurrent.futures import ProcessPoolExecutor
from time import monotonic, sleep

from mindtrace.replay import load
from mindtrace.settings import HOME, ROOT
from tools.intervene_v3 import actor, frames_for, identity

OUT = ROOT/'experiments'/'v3-live'/'controls'/'fixed'


def follow(job):
    key, uid, limit, wait = job
    rows, history = [], None
    for n in range(1,limit+1):
        path = HOME/'.careers'/key/f'{n:08d}.json'
        until = monotonic()+wait
        while not path.is_file() and monotonic()<until:
            sleep(3)
        m = load(path)
        i, p = next((j,r) for j,r in enumerate(m['players']) if r['uid']==uid)
        shadow = actor(m,i,history,'freeze')
        birth = 0. if m['model']=='v3-0' else .15
        first = None
        alive = changed = goal = 0
        for obs, saved, _, _, submitted in frames_for(m,p):
            # A locked brain does not learn from submitted actions. Do not feed
            # counterfactual commands paired with actual physical outcomes.
            plan = shadow.step(obs)
            assert all(d==birth for d in shadow.motives.drives.values())
            if not submitted or obs['self']['dead']:
                continue
            alive += 1
            if identity(plan)!=identity(saved):
                changed += 1
                goal += plan['goal']!=saved['goal']
                if first is None:
                    first = obs['tic']
        history = shadow.snapshot()
        rows.append(dict(career=key,model=m['model'],round=n,uid=uid,seat=p['id'],name=p['name'],
                         match=m['id'],locked=birth,live_submitted=alive,changed=changed,
                         goal=goal,first_in_round=first))
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--career',action='append',required=True)
    ap.add_argument('--through',type=int,default=100)
    ap.add_argument('--wait',type=int,default=0)
    args=ap.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    for key in args.career:
        first = load(HOME/'.careers'/key/'00000001.json')
        assert first['career']==key and first['model'] in ('v3-0','v3-15')
        jobs=[(key,p['uid'],args.through,args.wait) for p in first['players']]
        with ProcessPoolExecutor(max_workers=len(jobs)) as pool:
            rows=[r for block in pool.map(follow,jobs) for r in block]
        with (OUT/(key+'.csv')).open('w',encoding='utf-8-sig',newline='') as handle:
            writer=csv.DictWriter(handle,fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print(key,{k:sum(r[k] for r in rows) for k in ('live_submitted','changed','goal')},flush=True)


if __name__=='__main__':
    main()
