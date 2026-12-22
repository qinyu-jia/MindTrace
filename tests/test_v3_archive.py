"""Optional local evidence fixtures. Keep the archived policy fixed and change
only the attribution gate, never feed observer data into a counterfactual."""
from copy import copy
from collections import Counter

import pytest

from mindtrace.growth import POLICY
from mindtrace.replay import load
from mindtrace.settings import HOME
from tools.intervene_v3 import actor, frames_for
from tools.verify_v2 import compare
from tools.audit_bias_v3 import loss_bound


def examine(match, seat, tic):
    folder = HOME/match
    if not (folder/'manifest.json').exists():
        pytest.skip('original local matches unavailable')
    m=load(folder/'manifest.json')
    index=int(seat[1:])-1
    p=m['players'][index]
    state=load(folder/'before.json').get(p['uid'])
    observed=actor(m,index,state,'observed')
    # Run /3 segment extraction alongside /2 on identical actual choices.
    # Ignore its proposed updates, let the original drives and intents evolve.
    from mindtrace.pursuit import Pursuits
    side=copy(observed.motives)
    alternate=Pursuits(side, POLICY)
    for obs,b,action,body,submitted in frames_for(m,p):
        side.drives = observed.motives.drives.copy()
        side.drive_sources = observed.motives.drive_sources.copy()
        observed.step(obs)
        compare(observed.learning.episodes, b['episodes'], str(obs['tic']))
        side.source = observed.motives.source
        side.intents = observed.motives.intents
        alternate.observe(obs)
        if obs['tic']==tic:
            return b['episodes'],alternate.episodes
        if submitted and observed.options:
            observed.commit(action,body)
            alternate.commit(observed.me,observed.options[0],observed.enemy,observed.entries,action,body)
    raise AssertionError('missing tic')


@pytest.mark.parametrize('key,seat,tic,target,why',[
    ('20261221-125356-005750','P3',273,'P1','近期单一对象'),
    ('20261221-125356-005750','P2',1495,'P3','火箭'),
    ('20261221-125317-831cf4','P2',439,'P4','符号')])
def test_attribution_veto(key,seat,tic,target,why):
    old,new=examine(key,seat,tic)
    def hunt(rows):
        return next(e for e in rows if e['target']==target and e['kind']=='杀戮')
    assert hunt(old)['score']<0
    assert hunt(new)['R'] is None and hunt(new)['score']==0
    assert any(why in g for g in hunt(new)['gaps'])


def test_multiple_threats_are_one_episode():
    old,new=examine('20261221-125317-831cf4','P4',845)
    x,=[e for e in old if e['kind']=='求生']
    y,=[e for e in new if e['kind']=='求生']
    assert x['target']=='P3' and y['target'] is None
    assert {r['label'] for r in y['refs'] if '撤离行动' in r['label']}=={
        '撤离行动 · P3','撤离行动 · P1','撤离行动 · P2'}
    assert x['score']==y['score']


def test_after_death_sentinel_cannot_subtract_from_a_private_lower_bound():
    old,_=examine('20261221-125623-9670d3','P1',1469)
    counts=Counter()
    samples=[dict(tic=t,valid=True,life={'P4':1},damage={('P1','P4'):[amount]})
             for t,amount in [(1271,0),(1279,15),(1283,15),(1469,-1)]]
    loss_bound(old[0],samples,'P1',counts)
    assert counts['observer_missing']==1 and not counts['observer_inconsistent']
