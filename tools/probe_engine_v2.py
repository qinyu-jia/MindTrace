"""Real-engine fixtures only. No fixture policy is imported by a match.

wsl.exe -d IKTV-EM -- engine/.linux/bin/python -m tools.probe_engine_v2
"""
from __future__ import annotations

import argparse
from datetime import datetime
import json
import math
import tempfile
import traceback
from contextlib import contextmanager
from pathlib import Path

from mindtrace.arena import Arena
from mindtrace.body import Body
from mindtrace.brain import Brain, NAMES
from mindtrace.senses import player, vision, filter_events, truth_events, xy
from mindtrace.simulation import Simulation, IDLE, ROOT


class Fixture:
    def __init__(self, sim, arena, spawns):
        self.sim, self.arena = sim, arena
        self.offset = 0
        self.world = [None] * len(spawns)
        self.raw = []
        # Deathmatch can telefrag at tic 1. Let the forced respawns settle,
        # then bind test roles by physical positions rather than connection order.
        for _ in range(50):
            sim.advance(self.idle(), 2)
        self.step()
        self.slots = [next(i for i,p in enumerate(self.world)
                           if not p['dead'] and xy(p)==s[:2]) for s in spawns]
        self.raw.clear()
        self.step(self.idle())

    def idle(self):
        return [IDLE.copy() for _ in self.world]

    def step(self, actions=None, *, interval=2):
        if actions is not None:
            self.sim.advance(actions, interval)
        states = self.sim.states()
        self.tic = states[0].tic
        prev = self.world
        self.world = [player(s,i,prev[i]) for i,s in enumerate(states)]
        rows = []
        if self.sim.file.exists():
            with self.sim.file.open() as f:
                f.seek(self.offset)
                rows = [json.loads(line) for line in f]
                self.offset = f.tell()
        self.raw.extend(rows)
        self.truth = truth_events(rows,self.world,prev,self.tic,True)
        self.views = []
        for s,me in zip(states,self.world):
            vis = vision(s,me,self.world,self.arena)
            events = filter_events(me,vis,self.truth,self.arena)
            self.views.append(dict(tic=self.tic,self=me,visible=vis,
                                   events=events,gone=[],feedback=''))

    def action(self, body, index, *, aim=None, dest=None, fire=False):
        obs = self.views[index]
        obs['feedback'] = body.feedback(obs['self'])
        return body.execute(obs, dict(look=aim,destination=dest,fire=fire), 2)


@contextmanager
def fixture(spawns, *, walls=(), items=()):
    with tempfile.TemporaryDirectory(prefix='mt-verify-') as tmp:
        path = Path(tmp)
        arena = Arena(blocks=list(walls))
        arena.build(path/'arena.wad', spawns=spawns, items=items)
        with Simulation(path,len(spawns),42) as sim:
            if not sim.custom:
                raise RuntimeError('The fixtures require the patched, Linux ViZDoom 1.3.3 binary')
            yield Fixture(sim,arena,spawns)


def rocket(log, victim_x=300, sidestep=True):
    """Player faces west. A wall spoils a left strafe. A bystander is behind another wall."""
    spawns = [(-380,0,0),(victim_x,0,180),(380,240,180)]
    with fixture(spawns, walls=[(180,-100,224,-16),(-60,145,500,165)],
                 items=[(-380,0,2003)]) as w:
        launcher, victim, third = w.slots
        body = Body(w.arena,v2=True)
        trace, pain, sounds = [], [], []
        log.update(spawns=spawns, slots=w.slots, dodge=trace, pain=pain,
                   bystander=sounds, events=w.raw)
        for i in range(95):
            acts = w.idle()
            me = w.world[victim]
            owner = w.world[launcher]
            # Briefly move across the launcher. The game only awards a pickup on motion.
            acts[launcher][1] = int(i==1)
            acts[launcher][8] = 1
            acts[launcher][0] = int(i==55)
            if i>=56 and not me['dead']:
                target = next((xy(v) for v in w.views[victim]['visible']
                               if v['id']==owner['id']), None)
                action, report = w.action(body,victim,aim=target,fire=target is not None)
                if report['paths']:
                    trace.append(dict(tic=w.tic, position=xy(me), command=action,
                                      paths=report['paths'], trigger=report['trigger']))
                if sidestep:
                    acts[victim] = action
            if i>=55:
                sounds.extend(w.views[third]['events'])
                pain.extend(e for e in w.views[victim]['events'] if e['type']=='hurt')
            if any(e['type']=='explosion' for e in w.truth):
                log['impact'] = dict(tic=w.tic,position=xy(me),hp=me['hp'],
                    wall_blocks_listener=not w.arena.visible(xy(me),xy(w.world[third])),
                    shooter_visible=any(v['id']==owner['id'] for v in w.views[victim]['visible']))
            w.step(acts)
        assert log['impact']['wall_blocks_listener']
        assert any(s['name']=='爆炸声' for s in sounds)
        assert all(s['type']=='sound' and not s['source'] and 'x' not in s for s in sounds)
        impacts = [e for e in w.raw if e['kind']=='damage' and
                   e['target']==w.world[victim]['slot']]
        if not sidestep:
            assert any(not e['splash'] and e['dx'] for e in impacts)
            assert any(e['splash'] for e in impacts)
            return
        assert trace and trace[0]['paths'][1]['losesSight']
        assert trace[0]['paths'][2]['chosen'] and trace[0]['command'][2]>0
        assert log['impact']['position'][1]>40 and log['impact']['shooter_visible']
        during = [e['tic'] for e in w.raw if e['kind']=='fire' and
                  e['actor']==w.world[victim]['slot'] and
                  trace[0]['tic']<=e['tic']<=log['impact']['tic']]
        log['return_fire'] = during
        assert during
        if victim_x==300:
            assert not impacts and log['impact']['hp']==100
        else:
            assert impacts and all(e['splash'] for e in impacts)
            assert pain and all(e['source'] is None and e['yaw'] is not None for e in pain)
            assert all(abs((e['yaw']-hit['yaw'])%360-180)<46 for hit,e in zip(impacts,pain,strict=True))


def double_hit(log):
    with fixture([(-220,0,0),(0,0,180),(220,0,180)]) as w:
        a,b,c = w.slots
        log.update(events=w.raw,slots=w.slots)
        for i in range(45):
            acts = w.idle()
            # The host applies an input one tic before its peers. Offset the
            # host by one, then check the actual damage tics in the event feed.
            for shooter in (a,c):
                acts[shooter][0] = int(i==6+int(shooter==0))
            w.step(acts,interval=1)
            hurts = [e for e in w.views[b]['events'] if e['type']=='hurt']
            if len(hurts)==2:
                log.update(capture=w.tic, hurts=hurts,
                           visible=[v['id'] for v in w.views[b]['visible']])
                assert len({e['tic'] for e in hurts})==1
                assert {e['yaw'] for e in hurts}=={0,180}
                for hurt in hurts:
                    face = w.world[a]['id']
                    attributed = hurt['yaw']==180 and face in log['visible']
                    assert hurt['source']==(face if attributed else None)
                assert sum(e['amount'] for e in hurts)==100-w.world[b]['hp']
                return
        raise AssertionError('expected simultaneous damage from opposite sides')


def cover(log, v2=False):
    """Hold the observer in place; feed its views to the decision kernel without moving it."""
    with fixture([(-180,0,0),(210,0,180)], walls=[(-100,24,-56,280)],
                 items=[(-180,180,2012),(-180,212,2001)]) as w:
        runner, watcher = w.slots
        brain = Brain(dict.fromkeys(NAMES,1.),w.arena,42,v2=v2,trace=v2,match='probe')
        move, gun = Body(w.arena,v2=True), Body(w.arena,v2=True)
        key = w.world[runner]['id']
        last = None
        log.update(events=w.raw,slots=w.slots,tactics=[],v2=v2)
        for i in range(240):
            me = w.world[runner]
            obs = w.views[watcher]
            plan = brain.step(obs)
            visible = next((v for v in obs['visible'] if v['id']==key),None)
            actions = w.idle()
            if visible:
                assert not {'hp','armor','ammo','weapons'} & visible.keys()
                last = dict(tic=w.tic,seen=visible,hp=me['hp'])
            if 'injury' not in log:
                if me['hp']<=75:
                    log['injury'] = dict(tic=w.tic,hp=me['hp'],weapon=me['weapon'])
                else:
                    actions[watcher],_ = w.action(gun,watcher,aim=xy(me),fire=True)
            if 'injury' in log:
                actions[runner],_ = w.action(move,runner,dest=(-180,240))
                if not visible and last:
                    slot = brain.memory.get(key)
                    assert slot.seen==last['tic']
                    assert slot.fact['weapon']==last['seen']['weapon']
                    assert slot.fact['injury']==last['seen']['injury']
                    if me['weapon']==3 and me['hp']>log['injury']['hp']:
                        log.setdefault('hidden',dict(tic=w.tic,hp=me['hp'],weapon=me['weapon'],
                                                      retained=slot.summary(w.tic),last=last))
                    if not log['tactics'] or log['tactics'][-1]['tactic']!=plan['tactic']:
                        log['tactics'].append(dict(tic=w.tic,tactic=plan['tactic'],reason=plan['reason']))
            w.step(actions)
        assert 'hidden' in log
        assert any(t['tactic']=='等待' for t in log['tactics'])
        assert log['tactics'][-1]['tactic']!='等待'


def range_test(log):
    """Pistol tracking vs a lateral target followed by an empty-magazine fallback."""
    with fixture([(-160,0,0),(160,0,180)]) as w:
        a,b = w.slots
        gun = Body(w.arena,v2=True)
        target = Body(w.arena,v2=True)
        log.update(slots=w.slots,events=w.raw)
        sample_errors = []
        for i in range(500):
            acts = w.idle()
            shooter = w.world[a]
            actor = next((v for v in w.views[a]['visible'] if v['kind']=='enemy'),None)
            aim = xy(actor) if i<54 and actor else (-160,320)
            acts[a],report = w.action(gun,a,aim=aim,fire=True)
            if i<54:
                acts[b],_ = w.action(target,b,dest=(160,130 if i<22 else -130))
                if actor:
                    sample_errors.append(abs(report['trigger']['error']))
                log['follow'] = dict(tic=w.tic, visible_frames=len(sample_errors),
                    mean_abs_degrees=round(sum(sample_errors)/max(1,len(sample_errors)),3),
                    hits=shooter['hits'],shots=sum(e['kind']=='fire' for e in w.raw))
            if shooter['ammo']==0 and shooter['weapon']==2:
                log.setdefault('empty',dict(tic=w.tic,trigger=report['trigger']))
            if shooter['weapon']==1:
                log['fist'] = dict(tic=w.tic,ammo=shooter['ammo'])
                break
            w.step(acts)
        assert log['follow']['hits']>=1
        assert 'empty' in log and 'fist' in log


def route_test(log):
    """A pillar blocks the direct route to a narrow passage."""
    walls = [(-160,-100,-64,100),(80,30,144,300),(80,-300,144,-30)]
    with fixture([(-380,0,0),(420,196,180)],walls=walls) as w:
        walker,other = w.slots
        body = Body(w.arena,v2=True)
        goal = (300,0)
        log.update(route=[],start=xy(w.world[walker]),walls=walls,goal=goal)
        for i in range(160):
            actions=w.idle()
            me=w.world[walker]
            actions[walker],report=w.action(body,walker,dest=goal)
            if i%5==0 or '脱困' in report['move']:
                log['route'].append(dict(tic=w.tic,position=xy(me),move=report['move']))
            if math.dist(xy(me),goal)<20:
                log['arrival'] = dict(tic=w.tic,position=xy(me))
                return
            w.step(actions)
        raise AssertionError('controller did not reach goal')


def blocked(log):
    """A stationary actor physically obstructs the otherwise clear straight route."""
    with fixture([(-220,0,0),(0,0,180)]) as w:
        walker,_ = w.slots
        body = Body(w.arena,v2=True)
        log.update(motion=[])
        for i in range(85):
            actions = w.idle()
            p = xy(w.world[walker])
            dest = None if i<16 else (220,0)
            actions[walker],report = w.action(body,walker,dest=dest)
            if i<16:
                assert report['move']=='停留'
            if i%3==0:
                log['motion'].append(dict(tic=w.tic,position=p,feedback=report['feedback'],
                                          move=report['move']))
            if '脱困' in report['move']:
                log.setdefault('attempt',dict(tic=w.tic,position=p))
            if 'attempt' in log and math.dist(p,log['attempt']['position'])>35:
                log['freed'] = dict(tic=w.tic,position=p)
                return
            w.step(actions)
        raise AssertionError('No displacement after obstruction')


def self_splash(log):
    """One rocket hits a wall in front of an armored shooter."""
    with fixture([(-380,0,0),(380,0,180)],walls=[(-304,-100,-268,100)],
                 items=[(-380,0,2003),(-380,0,2018)]) as w:
        owner,other = w.slots
        log.update(events=w.raw,slots=w.slots)
        for i in range(90):
            acts = w.idle()
            acts[owner][1] = int(i==1)
            acts[owner][8] = 1
            acts[owner][0] = int(i==50)
            me = w.world[owner]
            if i==50:
                log['before'] = dict(hp=me['hp'],armor=me['armor'],taken=me['taken'])
            hurts = [e for e in w.views[owner]['events'] if e['type']=='hurt']
            if hurts:
                log.update(tic=w.tic,hurts=hurts,
                           after=dict(hp=me['hp'],armor=me['armor'],taken=me['taken']))
                assert all(e['source'] is None for e in hurts)
                assert any(e['type']=='damage' and e['actor']==e['target']==me['id']
                           and e['raw']['splash'] for e in w.truth)
                assert me['hp']<100 and me['armor']<log['before']['armor']
                assert sum(e['amount'] for e in hurts)==me['taken']-log['before']['taken']
                return
            w.step(acts)
        raise AssertionError('Expected an armored self-hit')


PROBES = {
    'dodge':rocket,
    'splash':lambda log:rocket(log,380),
    'direct':lambda log:rocket(log,380,False),
    'double':double_hit,
    'cover':cover,
    'cover_v2':lambda log:cover(log,True),
    'range':range_test,
    'route':route_test,
    'blocked':blocked,
    'self':self_splash,
}


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('probes',nargs='*')
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    parser.add_argument('--out', type=Path,
                        default=ROOT/'docs/verification'/f'engine-{stamp}.json')
    args=parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    print(args.out, flush=True)
    cases = {}
    for name in args.probes or PROBES:
        case=cases[name]={}
        try:
            PROBES[name](case)
            case['passed']=True
        except Exception:
            case.update(passed=False,error=traceback.format_exc())
        print(f"{name} = {case['passed']}",flush=True)
        args.out.parent.mkdir(exist_ok=True,parents=True)
        args.out.write_text(json.dumps(cases,indent=2,ensure_ascii=False),encoding='utf8')
    if not all(c['passed'] for c in cases.values()):
        raise SystemExit(1)
