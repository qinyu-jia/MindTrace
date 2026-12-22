"""Recreate a hub100 round outside the career and compare every recorded trace."""
import argparse
import gzip
from hashlib import sha256
from pathlib import Path
import shutil
import tempfile
import time

from mindtrace.archive import save,read_trace
from mindtrace.arena import Arena
from mindtrace.career import read, roster
from mindtrace.participant import Participant
from mindtrace.recording import Recording,revision
from mindtrace.run import play
from mindtrace.settings import HOME, ROOT
from mindtrace.simulation import CUSTOM,Simulation
from tools.hundred import OUT,history


def digest(path):
    with gzip.open(path,'rb') as data:
        return sha256(data.read()).hexdigest()


def reproduce(m,video=False):
    source=HOME/m['id']
    assert m['revision'] in (revision(ROOT/'mindtrace'),revision(OUT/'source'/'mindtrace'))
    # Only the catalog adapter changed after the experiment.
    for src in (OUT/'source'/'mindtrace').glob('*.py'):
        if src.name!='replay.py' and src.read_bytes()!=(ROOT/'mindtrace'/src.name).read_bytes():
            raise RuntimeError('simulation source differs from archived version')
    assert m['engine_sha256']==sha256(CUSTOM.read_bytes()).hexdigest()
    assert m['map_sha256']==sha256((source/'arena.wad').read_bytes()).hexdigest()
    seats={p['id']:p['uid'] for p in m['players']}
    m=dict(m,anomalies=[],players=roster(m))
    arena=Arena(m['map'])
    before=read(source/'before.json')
    actors=[Participant(arena,m,i,seats,before,True) for i in range(len(seats))]
    result=dict(round=m['round'],match=m['id'],seed=m['seed'],differences={})
    with tempfile.TemporaryDirectory(prefix='mt-repeat-') as tmp:
        folder=Path(tmp)/m['id']
        folder.mkdir()
        shutil.copyfile(source/'arena.wad',folder/'arena.wad')
        with Simulation(folder,len(actors),m['seed'],custom=True,distinct=True) as sim:
            # Network clients can join in another order. Restore the recorded
            # seat-to-engine-slot permutation before sending the first command.
            slots = [p['slot'] for p in next(read_trace(source/'observer.gz'))['world']]
            clients = {int(s.game_variables[0])+1:g for s,g in zip(sim.states(),sim.clients)}
            assert sorted(slots) == sorted(clients)
            sim.clients = [clients[s] for s in slots]
            result['slots']=slots
            with Recording(folder,seats,trace=True,video=video) as recording:
                play(sim,actors,m,recording,folder)
        for k in ['observer',*seats]:
            old,new=source/(k+'.gz'), folder/(k+'.gz')
            if digest(old)!=digest(new):
                from itertools import zip_longest
                for a,b in zip_longest(read_trace(old),read_trace(new)):
                    if a!=b:
                        result['differences'][k]=(a or b)['tic']
                        break
        if read(source/'after.json')!={a.uid:a.brain.snapshot() for a in actors}:
            result['differences']['after']=True
        if video and not result['differences']:
            dest=OUT/'recovered'/m['id']
            dest.mkdir(parents=True,exist_ok=False)
            for k in seats:
                for ext in ('.jpgs','.idx'):
                    shutil.copyfile(folder/(k+ext),dest/(k+ext))
            result['video']=str(dest)
    return result


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--round',type=int,choices=range(1,101))
    ap.add_argument('--video',action='store_true')
    args=ap.parse_args()
    if args.video and not args.round:
        ap.error('choose one round for image recovery')
    store=OUT/'checks'
    store.mkdir(parents=True,exist_ok=True)
    for n in ([args.round] if args.round else range(1,101)):
        path=store/f'{n:03}.json'
        if not args.round and (n%10==0 or path.exists()):
            continue
        for _ in range(150):
            series=history()
            if len(series)>=n:
                break
            time.sleep(2)
        else:
            raise TimeoutError(n)
        result=reproduce(series[n-1],args.video)
        print('CHECK',result,flush=True)
        if args.video and result['differences']:
            raise RuntimeError('nonidentical reconstruction')
        if not args.video:
            save(path,result)
        if result['differences'] and n<=2:
            raise RuntimeError('first mismatch')


if __name__=='__main__':
    main()
