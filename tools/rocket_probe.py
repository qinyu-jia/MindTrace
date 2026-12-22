"""Controlled multiplayer probe. Commands here are test fixtures, never bot logic."""
from pathlib import Path
from tempfile import TemporaryDirectory

from mindtrace.arena import Arena
from mindtrace.senses import player, vision, truth_events, filter_events
from mindtrace.simulation import Simulation, ROOT, IDLE


def probe(dst):
    arena=Arena('map01',blocks=[])
    # First start is reproducible for seed 42 in this list; test identifies
    # the two slots by position after actual spawn.
    arena.build(dst/'arena.wad',items=[(-380,0,2003),(380,0,2010)],
                spawns=[(-380,0,0),(380,0,180)])
    found=0
    with Simulation(dst,2,42) as sim:
        if not sim.custom:
            raise RuntimeError('this probe requires the patched executable')
        prev=[None,None]
        pos=0
        for i in range(225):
            states=sim.states()
            tic=states[0].tic
            ps=[player(s,j,prev[j]) for j,s in enumerate(states)]
            shooter=min(ps,key=lambda p:p['x'])
            actions=[IDLE.copy(),IDLE.copy()]
            who=ps.index(shooter)
            victim=ps[1-who]
            if i<35 and shooter['weapon']!=5:
                actions[who][2]=-20 if i<12 else 22 if i<26 else 0
                actions[who][8]=1
            else:
                # Aim a bit past the stationary opponent, to hit the right wall with splash.
                target=(512,victim['y']+77)
                from mindtrace.senses import bearing,delta,xy
                turn=delta(bearing(xy(shooter),target),shooter['yaw'])
                actions[who][3]=-max(-15,min(15,turn/2))
                actions[who][0]=int(i>55 and abs(turn)<.8 and shooter['weapon']==5)
                actions[who][8]=1
            got=[]
            if sim.file.exists():
                import json
                with sim.file.open() as f:
                    f.seek(pos)
                    got=[json.loads(s) for s in f]
                    pos=f.tell()
            truth=truth_events(got,ps,prev,tic,True)
            for e in truth:
                if not (e['type']=='damage' and e['target']==victim['id'] and e['raw']['splash'] and e['x']>victim['x']):
                    continue
                out=filter_events(victim,vision(states[1-who],victim,ps,arena),[e],arena)
                print(tic,e,out,flush=True)
                assert e['raw']['x']>victim['x'], 'fixture should detonate behind the target'
                assert out[0]['source'] is None
                assert (out[0]['yaw']-victim['yaw'])%360 in (135,180,225),out
                found+=1
                break
            if found:
                return
            prev=ps
            sim.advance(actions,2)
    raise AssertionError('No qualifying rear splash occurred')


if __name__=='__main__':
    with TemporaryDirectory(prefix='mt-probe-') as d:
        probe(Path(d))


