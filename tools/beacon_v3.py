"""Recheck Beacon by restoring one drive immediately after perception.

Independent of score ablations: rebuild both bodies and compare every preceding
observation, actual decision and submitted command. Never project past divergence.
"""
from base64 import b64encode
from html import escape
from pathlib import Path

from mindtrace.archive import dumps, save
from mindtrace.motives import IMPROVE
from mindtrace.settings import HOME, ROOT
from mindtrace.replay import load
from tools.intervene_v3 import actor, commands, frames_for, brief, identity
from tools.verify_v2 import compare

KEY = '20261221-125903-2e1762'
STOP = 1323
OUT = ROOT/'experiments'/'v3-live'/'beacon'


def trial(m, p, state, data, remove):
    brain = actor(m, 0, state, 'observed', trace=True)
    body = commands(m)
    settle = brain.learning.observe
    seen = []

    def restore(obs):
        d = brain.motives
        previous = d.drives[IMPROVE], d.drive_sources[IMPROVE]
        settle(obs)
        if obs['tic']==remove:
            # Only one update of this dimension, no intervening decision.
            ep, = [e for e in brain.learning.episodes if e['kind']==IMPROVE]
            assert previous[0]==ep['before'] and ep['after']!=ep['before']
            assert ep['after']==d.drives[IMPROVE]
            d.drives[IMPROVE], d.drive_sources[IMPROVE] = previous

    brain.learning.observe = restore
    for j,(obs, saved, action, report, submitted) in enumerate(data):
        tic = obs['tic']
        assert body.feedback(obs['self']) == obs['feedback']
        plan = brain.step(obs)
        command, actual = body.execute(obs,plan,m['step'])
        if not remove:
            compare(plan, saved, str(tic))
            compare(command, action, str(tic))
        if submitted:
            brain.commit(command,actual)
        if tic in (113,429,487,489,537,573,1243,1283,1285,1289,1323):
            seen.append(dict(tic=tic, life=obs['self']['life'], weapons=obs['self']['weapons'],
                drive=plan['drives'][IMPROVE], changes=[e['text'] for e in plan['journal']
                if e['phase']=='意图' and 'Chaingun@-800,-368' in e['text']]))
        changed = identity(plan)!=identity(saved)
        if changed or tic==STOP:
            assert tic==STOP
            return dict(remove=remove, changed=changed, prior_samples=j,
                        submitted=submitted, command=command, timeline=seen,
                        ranking=[brief(o) for o in plan['options'][:3]])
        compare(command,action,str(tic))
    raise AssertionError('truncated')


def main():
    m = load(HOME/KEY/'manifest.json')
    p = m['players'][0]
    assert p['name']=='灯塔' and p['id']=='P1' and m['round']==20
    state = load(HOME/KEY/'before.json')[p['uid']]
    data = list(frames_for(m,p))
    trials = [trial(m,p,state,data,n) for n in (None,113,489,537,1243,1285)]
    assert trials[2]['changed'] and not trials[0]['changed']
    assert trials[2]['command']!=trials[0]['command']
    for t in trials:
        print(t['remove'],t['changed'],t['command'][:4],[(o['tactic'],o['score']) for o in t['ranking']])
    OUT.mkdir(exist_ok=True,parents=True)
    report=dict(match=KEY,seat=p['id'],uid=p['uid'],through=STOP,trials=trials)
    save(OUT/'recheck.json',report)
    # Portable, real first-person frames only. Never render a hypothetical outcome.
    positions=load(HOME/KEY/'P1.idx')
    template=Path(__file__).with_suffix('.html').read_text(encoding='utf8')
    cards=[]
    with (HOME/KEY/'P1.jpgs').open('rb') as stream:
        for n, caption in ((429,'决定去拿霰弹枪'),(489,'武器栏新增霰弹枪'),
                           (573,'重生，只剩基础装备'),(1289,'看见机枪，形成意图'),(1323,'转向机枪')):
            index=(n-m['first_tic'])//m['step']
            assert data[index][0]['tic']==n
            offset,end=positions[index:index+2]
            stream.seek(offset)
            image=b64encode(stream.read(end-offset)).decode()
            cards.append(f'<a href="http://127.0.0.1:8765/?match={KEY}&amp;p=P1&amp;tic={n}&amp;tab=intent">'
                         f'<img alt="" src="data:image/jpeg;base64,{image}"><b>T{n}</b>{escape(caption)}</a>')
    html=template.replace('<!--STILLS-->', ''.join(cards)).replace('/*TRIALS*/[]',dumps(trials).replace('<',r'\u003c'))
    (OUT/'index.html').write_text(html,encoding='utf8')


if __name__=='__main__':
    main()
