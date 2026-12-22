"""Run one resumable, append-only 100-round career. No elimination."""
import argparse
import json
import shutil
import time
import traceback
from pathlib import Path

from mindtrace import career
from mindtrace.archive import save
from mindtrace.run import run
from mindtrace.settings import DEFAULT, HOME, ROOT, new_id

NAME = '北环百局 · 同四人'
OUT = ROOT / 'experiments' / 'hub100'
FIRST_SEED = 12101


def history(name=NAME):
    found = [c for c in career.careers(HOME) if c['name'] == name]
    if len(found)>1:
        raise ValueError('ambiguous series')
    return [career.read(HOME/key/'manifest.json') for key in found[0]['matches']] if found else []


def check(m, last):
    n = last['round']+1 if last else 1
    assert (m['round'], m['map'], m['seconds'], m['seed'], m['video'], m['trace']) == (
        n, 'map04', 45, FIRST_SEED+n-1, n%10==0, True)
    assert not m.get('selection') and m['previous']==(last['id'] if last else None)
    if last:
        old = career.roster(last)
        assert old[1:]+old[:1] == career.roster(m)
        assert career.read(HOME/m['id']/'before.json') == career.read(HOME/last['id']/'after.json')
        for field in ('engine_sha256','revision','config','map_sha256'):
            assert last[field]==m[field], field
    assert m['enhanced'] and m['distinct_starts']


def main():
    import fcntl
    ap = argparse.ArgumentParser()
    ap.add_argument('--through',type=int,default=100,choices=range(1,101))
    ap.add_argument('--study',choices=career.MODELS,help="Separate V3 study; omit for original hub100")
    ap.add_argument('--revision-check',action='store_true',help='Separate post-audit validation series')
    args=ap.parse_args()
    limit=args.through
    name = f"北环 · 第三阶段 · {args.study}" if args.study else NAME
    out = ROOT/'experiments'/'v3-live'/args.study if args.study else OUT
    if args.revision_check:
        if args.study not in ('v3-0','v3-15'):
            ap.error('revision checks require a V3 model')
        name += ' · 归因复验'
        out = out.parent/'revision'/args.study
    out.mkdir(parents=True,exist_ok=True)
    lock=(out/'runner.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    career.recover(HOME)
    last=None
    for m in history(name):
        check(m,last)
        last=m
    for n in range(last['round']+1 if last else 1,limit+1):
        if shutil.disk_usage(HOME).free<2_000_000_000:
            raise OSError('less than 2 GB remaining')
        spec=dict(DEFAULT,career='new',career_name=name,seconds=45,map='map04',seed=FIRST_SEED+n-1)
        if args.study:
            spec['model']=args.study
        if last:
            roles=career.roster(last)
            spec.update(players=roles[1:]+roles[:1],previous=last['id'],career=last['career'])
        for attempt in range(3):
            folder=HOME/new_id()
            folder.mkdir()
            save(folder/'spec.json',spec)
            print('START',n,folder.name,flush=True)
            try:
                m=run(spec,folder,video=n%10==0,trace=True)
                break
            except Exception:
                traceback.print_exc()
                if attempt==2 or (folder/'completed.json').exists() or (folder/'manifest.json').exists():
                    raise
                time.sleep(2)
        check(m,last)
        last=m
        print('DONE',n,m['id'],m['career'],m['elapsed'],m['anomalies'],flush=True)
        save(out/'progress.json',dict(completed=n,career=m['career'],last=m['id']))


if __name__=='__main__':
    main()
