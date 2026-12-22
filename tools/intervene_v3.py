"""One change at a time. Stop each alternative at its first different decision.

The subject's actual sensory inputs, prior executable choices, matched UID, and
matched seat are held fixed. No competing world trajectory is ever constructed.
"""
from __future__ import annotations

import argparse
import csv
import json
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from functools import lru_cache
from time import perf_counter
from unittest.mock import patch

from mindtrace.archive import read_trace, save
from mindtrace.arena import Arena
from mindtrace.body import Body
from mindtrace.brain import Brain, Config
from mindtrace.growth import evaluate
from mindtrace.memory import Slot
from mindtrace.motives import KINDS
from tools.verify_v2 import compare
from mindtrace.replay import decode_packet, load
from mindtrace.settings import HOME, ROOT

OUT = ROOT / 'experiments' / 'v3-live' / 'controls'
INPUTS = ('tic','self','visible','events','gone','feedback','final')
ACTION = ('goal','tactic','target','focus','fire','via','destination','look')
CONTROLS = ('observed','freeze','birth','reset','no-via','no-switch','log',
            'linear','additive','original','danger-symmetric','less-history','max-ammo')


def identity(plan):
    # libm differs by a few ULPs between Windows and Linux.
    return tuple(plan.get(k) for k in ACTION[:6]) + tuple(
        tuple(round(x,9) for x in plan.get(k) or ()) for k in ACTION[6:])


def compact(plan):
    return {k:plan.get(k) for k in ACTION[:6]}


def brief(option):
    return dict(**compact(option), score=option['score'], terms=option['terms'],
                support=option['support'])


@lru_cache(4)
def arena(name):
    return Arena(name)


class MaxAmmo(Brain):
    """Change only the reserve used for a compatible, already owned slot."""
    def _need(self, item):
        need = super()._need(item)
        if item['kind'] not in ('weapon','ammo') or not need:
            return need
        weapons = self.me['weapons']
        if item['kind']=='weapon' and str(item.get('weapon')) not in weapons:
            return need
        maximum = max((n for w,n in weapons.items() if w!='1'), default=0)
        return max(0., 1-maximum/22) * (1. if item['kind']=='ammo' else .08)


def actor(m, index, state, mode, trace=False):
    p = m['players'][index]
    cfg = Config(**m['config'])
    if mode in ('linear','additive','original','freeze'):
        cfg = replace(cfg, growth='fixed' if mode=='freeze' else mode)
    elif mode=='no-via':
        cfg = replace(cfg, en_route=False)
    elif mode=='no-switch':
        cfg = replace(cfg, retarget=0.)
    elif mode=='log':
        cfg = replace(cfg, log_value=True)
    elif mode=='reset':
        state = None
    elif mode=='birth' and state:
        # A single intervention on starting drives. Even old commitments remain.
        state = dict(state, drives=dict.fromkeys(KINDS, .15 if cfg.model=='v3-15' else 0.))
    elif mode=='less-history' and state:
        # Half the accumulated evidence, unchanged prior and current events.
        state = dict(state, people=[dict(row, **{k:row[k]*.5 for k in
            ('taken','dealt','wins','losses')}) for row in state['people']])
    cls = MaxAmmo if mode=='max-ammo' else Brain
    return cls(p['traits'], arena(m['map']), m['seed']+71*index, v2=True, trace=trace,
               match=m['id'], identities={r['id']:r['uid'] for r in m['players']},
               config=cfg, snapshot=state)


def commands(m):
    return Body(arena(m['map']), v2=True, check_progress=m['check_progress'],
                rocket_guard=m['rocket_guard'])


@contextmanager
def intervention(mode, subject, skip):
    # Each worker runs one condition at a time. No change to production code.
    if mode=='danger-symmetric':
        # Outcome notices are symmetric. Damage attribution is not.
        with patch.object(Slot, 'danger', property(
                lambda s:(40*s.losses+60)/(40*(s.losses+s.wins)+120))):
            yield
    elif mode=='skip':
        def without(*args, **kwargs):
            e = evaluate(*args, **kwargs)
            if skip==(subject.motives.source['tic'], len(subject.learning.episodes)):
                e.update(rate=0., after=e['before'], raw=e['before'])
            return e
        with patch('mindtrace.pursuit.evaluate', without):
            yield
    else:
        yield


def frames_for(m, p):
    for f in read_trace(HOME/m['id']/(p['id']+'.gz'), decode=decode_packet):
        yield ({k:f[k] for k in INPUTS}, f['brain'], f['action'], f['body'], f['submitted'])


def replay(m, index, state, mode, frames, skip=None):
    sub = actor(m, index, state, mode)
    p = m['players'][index]
    row = dict(career=m['career'], model=m['model'], round=m['round'], match=m['id'],
               uid=p['uid'], name=p['name'], seat=p['id'], mode=mode,
               samples=0, live=0, flip=False, command_changed=False, tic=None,
               original=None, alternative=None, original_value=None, alternative_value=None)
    spent = 0
    with intervention(mode, sub, skip):
        for obs, saved, action, body, submitted in frames:
            start = perf_counter()
            plan = sub.step(obs)
            if submitted and identity(plan)==identity(saved):
                sub.commit(action, body)
            spent += perf_counter()-start
            row['samples'] += 1
            if mode=='observed':
                assert identity(plan)==identity(saved), (row, obs['tic'])
                assert sub.motives.drives==saved['drives'], (row, obs['tic'])
                compare(sub.learning.episodes,saved['episodes'],f"{m['id']}/{p['id']}/{obs['tic']}")
            if not submitted or obs['self']['dead']:
                continue
            row['live'] += 1
            if identity(plan)!=identity(saved):
                row.update(flip=True,tic=obs['tic'], original=brief(saved['options'][0]),
                           alternative=brief(sub.options[0]))
                # Was the different plan physically actionable on the same prefix?
                motor = commands(m)
                for prior, old, cmd, _, _ in frames[:row['samples']]:
                    assert motor.feedback(prior['self']) == prior['feedback']
                    past = prior['tic'] < obs['tic']
                    changed, _ = motor.execute(prior, old if past else plan, m['step'])
                    if past:
                        compare(cmd,changed,f"{m['id']}/{p['id']}/{prior['tic']}")
                row.update(command_changed=any(abs(a-b)>1e-9 for a,b in zip(action,changed,strict=True)),
                           original_action=action,
                           alternative_action=changed)
                for key, opts, which in [('original_value',sub.options,saved),
                                          ('alternative_value',saved['options'],plan)]:
                    row[key] = next((o['score'] for o in opts if identity(o)==identity(which)), None)
                break
    row['ms'] = 1000*spent
    return row, sub


def measure(job):
    path, index, modes = job
    m = load(path)
    if m['config']['growth']!='square-product/2':
        raise ValueError('此组对照只适用于百局的归因版本 2')
    p = m['players'][index]
    state = load(HOME/m['id']/'before.json').get(p['uid'])
    frames = list(frames_for(m,p))
    assert len(frames)==m['frames']
    rows = []
    for mode in modes:
        row, brain = replay(m, index, state, mode, frames)
        if mode=='observed':
            assert brain.snapshot()==load(HOME/m['id']/'after.json')[p['uid']]
        rows.append(row)
    return rows


def single(path, seat, tic, episode):
    m = load(path)
    if m['config']['growth']!='square-product/2':
        raise ValueError('单段撤销对照只适用于百局的归因版本 2')
    index = next(i for i,p in enumerate(m['players']) if p['id']==seat)
    p = m['players'][index]
    state = load(HOME/m['id']/'before.json').get(p['uid'])
    data = list(frames_for(m,p))
    ep = next(s['episodes'][episode] for o,s,*_ in data if o['tic']==tic)
    assert ep['before'] != ep['after']
    replay(m,index,state,'observed',data)
    row,_ = replay(m,index,state,'skip',data,(tic,episode))
    return dict(**row, intervention=dict(tic=tic, episode=episode, record=ep))


def scan_changes(rows):
    """Try individual settlements preceding the first no-growth divergence."""
    for row in rows:
        if row['mode']!='freeze' or not row['flip']:
            continue
        path = HOME/row['match']/'manifest.json'
        m = load(path)
        index = next(i for i,p in enumerate(m['players']) if p['id']==row['seat'])
        p = m['players'][index]
        state = load(path.parent/'before.json').get(p['uid'])
        data = list(frames_for(m,p))
        steps = [(obs['tic'],i,ep) for obs,plan,*_ in data if obs['tic']<=row['tic']
                 for i,ep in enumerate(plan['episodes']) if ep['before']!=ep['after']]
        for tic,i,ep in steps:
            trial,_=replay(m,index,state,'skip',data[:row['samples']],(tic,i))
            if trial['flip']:
                yield dict(**trial, intervention=dict(tic=tic, episode=i, record=ep))


def run_batch(args):
    jobs = []
    for career in args.career:
        for n in args.rounds:
            path = HOME/'.careers'/career/f'{n:08d}.json'
            m = load(path)
            if m['career']!=career or m['round']!=n or not m['model'].startswith('v3'):
                raise ValueError(path)
            jobs.extend((path,i,args.modes) for i in range(len(m['players'])))
    out = OUT/args.label
    out.mkdir(exist_ok=True,parents=True)
    rows = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for group in pool.map(measure, jobs):
            rows.extend(group)
            print(group[0]['model'], group[0]['round'],group[0]['name'],
                  sum(int(r['flip']) for r in group),flush=True)
    save(out/'trials.json', rows)
    summary = []
    for model in dict.fromkeys(r['model'] for r in rows):
        for mode in args.modes:
            tests = [r for r in rows if r['mode']==mode and r['model']==model]
            summary.append(dict(model=model, mode=mode, players_matches=len(tests),
                first_changes=sum(r['flip'] for r in tests),
                action_changes=sum(r['command_changed'] for r in tests),
                prefix_live=sum(r['live'] for r in tests),
                ms_per_sample=sum(r['ms'] for r in tests)/sum(r['samples'] for r in tests)))
    with (out/'summary.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w = csv.DictWriter(f,fieldnames=list(summary[0]))
        w.writeheader()
        w.writerows(summary)
    if args.search:
        save(out/'single.json', list(scan_changes(rows)))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--career',action='append')
    ap.add_argument('--rounds',nargs='+',type=int,default=[1,10,25,50,75,100])
    ap.add_argument('--workers',type=int,default=4)
    ap.add_argument('--label',default='sample')
    ap.add_argument('--search',action='store_true')
    ap.add_argument('--modes',nargs='+',choices=CONTROLS,default=CONTROLS)
    ap.add_argument('--single',nargs=4,metavar=('MATCH','SEAT','TIC','EPISODE'))
    args=ap.parse_args()
    if args.single:
        key,who,t,i = args.single
        print(json.dumps(single(HOME/key/'manifest.json',who,int(t),int(i)),
                         ensure_ascii=False,indent=2))
    elif args.career:
        run_batch(args)
    else:
        ap.error('provide a career or a single episode')


if __name__=='__main__':
    main()
