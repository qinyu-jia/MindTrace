"""Verify archive alignment and locate concrete decision evidence."""
import argparse
import json
from collections import Counter
from pathlib import Path
from mindtrace.archive import read_trace


def check(folder, *, decode=json.loads):
    m=json.loads((folder/'manifest.json').read_text(encoding='utf8'))
    world=list(read_trace(folder/'observer.gz', decode=decode))
    counts=Counter()
    for i,p in enumerate(m['players']):
        key=p['id']
        frames=list(read_trace(folder/f'{key}.gz', decode=decode))
        assert len(frames)==len(world)==m['frames']
        if m['video']:
            index=json.loads((folder/f'{key}.idx').read_text())
            assert len(index)==len(frames)+1
            assert index[-1]==(folder/f'{key}.jpgs').stat().st_size
        last=None
        for row,obs in zip(frames,world,strict=True):
            assert row['tic']==obs['tic'] and row['self']==obs['world'][i]
            if last is not None:
                assert row['tic']-last['tic']==m['step']
            opts=row['brain']['options']
            for o in opts:
                assert abs(o['score']-sum(o['terms'].values()))<.001
                counts['scores']+=1
            if opts:
                assert (opts[0]['goal'],opts[0]['tactic'])==(row['brain']['goal'],row['brain']['tactic'])
            for f in row['visible']:
                assert not (set(f)&{'hp','armor','ammo','weapons'})
            if m['enhanced'] and last:
                hits=[e for e in obs['truth'] if e['type']=='damage' and e['target']==key]
                assert sum(e['amount'] for e in hits)==row['self']['taken']-last['self']['taken']
                assert sum(e['amount'] for e in row['events'] if e['type']=='hurt')==sum(e['amount'] for e in hits)
                counts['damage_events']+=len(hits)
            last=row
        changes=[(r['tic'],c,r['brain']['options'][0] if r['brain']['options'] else None)
                 for r in frames for c in r['brain']['changes'] if '回忆 [Medikit' in c or '遗忘 [Medikit' in c]
        for tic,change,opt in changes[:3]:
            print(key,tic,change,[opt['tactic'],opt['terms'],opt['score']] if opt else '')
    print(folder.name,m['frames'],m['tics_per_sec'],dict(counts))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('folders',nargs='+',type=Path)
    for p in ap.parse_args().folders:
        check(p)

