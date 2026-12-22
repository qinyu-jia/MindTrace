"""Controlled cognitive checks. No ViZDoom host, image or observer inputs."""
import json
from copy import deepcopy
from pathlib import Path

import pytest

from mindtrace.brain import Brain, Config, NAMES
from mindtrace.archive import read_trace
from mindtrace.arena import Arena
from mindtrace.motives import CONTACT, KILL, IMPROVE, SURVIVE, reinforce
from test_brain import Court, PACK, frame, sight


def actor(*, detail=True, identities=None, snapshot=None, config=None,
          match='opener', **traits):
    return Brain(dict(dict.fromkeys(NAMES, .5), **traits), Court(), 42, config=config,
                 v2=True, trace=detail, match=match, identities=identities, snapshot=snapshot)


def motives(plan):
    return {(x['kind'], x['target']): x['strength'] for x in plan['intents']}


def test_persistence_independent_encounters_and_readonly_lookup():
    assert reinforce(.4, .5) == pytest.approx(.7)
    b = actor()
    first = b.step(frame(1, sight()))
    before = deepcopy(first)
    for _ in range(100):
        b.memory.get('P2').summary(1)
    seen = b.step(frame(3, sight()))
    again = b.step(frame(35, sight()))
    assert motives(seen)[KILL,'P2'] < motives(first)[KILL,'P2'] < motives(again)[KILL,'P2']
    assert not any(j['phase']=='意图' for j in seen['journal'])
    assert first == before

    def delayed(persistence):
        brain = actor(persistence=persistence)
        brain.step(frame(0,sight()))
        return motives(brain.step(frame(70)))[KILL,'P2']
    assert delayed(1.) > delayed(.5) > delayed(0.)


def test_improvement_from_remembered_pack_has_a_verifiable_origin():
    b = actor()
    first = b.step(frame(0,PACK))
    assert (IMPROVE,'M1') not in motives(first)
    out = b.step(frame(2,hp=12))
    assert out['goal']=='改善自身状态'
    ref = next(r for r in out['options'][0]['refs'] if r['label']=='记忆中的线索')
    assert (ref['match'],ref['player'],ref['life'],ref['tic']) == ('opener','P1',1,0)
    assert [x['phase'] for x in out['journal']][-2:]==['选择','回忆']
    assert out['memory'][0]['seen']==0
    assert (IMPROVE,'M1') not in motives(b.step(frame(4,gone=['M1'])))


def test_coexisting_intents_and_compatible_actions():
    out = actor().step(frame(1,sight(),PACK,hp=20))
    assert {(CONTACT,None),(KILL,'P2'),(SURVIVE,'P2'),(CONTACT,'P2'),(IMPROVE,'M1')} <= motives(out).keys()
    pack = next(o for o in out['options'] if o['focus']=='M1')
    assert {p['kind'] for p in pack['support']} == {IMPROVE, KILL}
    assert pack['fire'] and pack['look'] and pack['destination']
    for choice in out['options']:
        assert choice['score']==pytest.approx(sum(choice['terms'].values()))
        for p in choice['support']:
            assert choice['terms']['意图·'+p['kind']]==p['points']
    assert out['options'][0]['score'] >= out['options'][1]['score']


def test_no_shadow_identity_and_kill_completion():
    b = actor(config=Config(slots=1))
    b.step(frame(1, sight()))
    new = b.step(frame(3,sight('P3')))
    assert (KILL,'P2') not in motives(new)
    unknown = b.step(frame(5,events=[dict(type='hurt', amount=25, source=None)]))
    assert not any(s['taken'] for s in unknown['memory'] if s['kind']=='enemy')
    b = actor()
    b.step(frame(1,sight()))
    death = b.step(frame(2,hp=0,dead=True,events=[dict(type='death',source='P2')]))
    assert motives(death)[KILL,'P2'] > .5
    killed = b.step(frame(9,life=2,events=[dict(type='kill',source='P2')]))
    assert (KILL,'P2') not in motives(killed)
    assert b.memory.history('P2').wins == 1


def test_career_transfer_never_discloses_seat_until_recognition():
    b = actor(identities={'P1':'self', 'P2':'old'})
    for t in (1,30,60):
        b.step(frame(t, sight(), PACK))
    b.step(frame(62,events=[dict(type='death',source='P2')],dead=True,hp=0))
    snapshot = json.loads(json.dumps(b.snapshot()))
    old = deepcopy(snapshot)
    other = actor(match='new', identities={'P1':'self','P2':'new','P3':'old'}, snapshot=snapshot)
    initial = other.step(frame(1))
    assert initial['drives']==snapshot['drives']
    assert {s['id'] for s in initial['memory']} == {'@old'}
    assert initial['memory'][0]['x'] is None
    assert not any(x['target']=='P3' for x in initial['intents'])
    other.step(frame(2,sight('P2')))
    assert other.memory.history('P2').losses == 0
    returned = other.step(frame(3,sight('P3')))
    assert other.memory.history('P3').losses == 1
    assert other.memory.history('P3').origin['match']=='opener'
    assert any('认出' in j['text'] for j in returned['journal'])
    assert any(r['match']=='opener' for x in returned['options'] for r in x['refs'])
    assert old==snapshot
    newcomer = actor(match='later', identities={'P1':'self','P2':'new'}, snapshot=snapshot)
    newcomer.step(frame(1,sight('P2')))
    assert 'old' in {s['uid'] for s in newcomer.snapshot()['people']}


def test_trace_toggle_and_unrelated_observer_data():
    a, b = actor(), actor(detail=False)
    for sample in (frame(1,sight()), frame(3,PACK,hp=11), frame(5,sight('P3')),
                   frame(7,events=[dict(type='death',source='P3')],dead=True,hp=0)):
        x = a.step(dict(**sample, world=['secret'], truth=['secret']))
        y = b.step(sample)
        assert all(x[k]==v for k,v in y.items())
        assert a.snapshot()==b.snapshot()
        assert 'secret' not in json.dumps(x)
        assert [j['order'] for j in x['journal']] == list(range(len(x['journal'])))


def test_switch_alone_is_not_a_supply_deficit():
    b = actor()
    before = b.step(frame(1))
    after = b.step(frame(3, weapon=1, ammo=-1))
    assert before['drives'][IMPROVE] == after['drives'][IMPROVE]


def test_full_health_refusal_and_unknown_bad_news():
    b = actor()
    start = b.step(frame(1, PACK, sight()))
    assert any("M1" in x and "暂无补给需求" in x for x in start["rejected"])
    assert not any(x["focus"] == "M1" for x in start["options"])
    # No kill feed to a third party. Unseen events must never cancel the pursuit.
    lost = b.step(dict(frame(3), truth=[dict(type="death", actor="P3", target="P2")]))
    assert (KILL, "P2") in motives(lost)
    assert motives(lost)[KILL, "P2"] < motives(start)[KILL, "P2"]
    resolved = b.step(frame(5, events=[dict(type="kill", source="P2")]))
    assert (KILL, "P2") not in motives(resolved)
    assert b.memory.history("P2").wins == 1


def test_old_observations_v2_with_and_without_recording():
    """Optional local evidence. Replay recorded inputs only. Never relabel the old match."""
    folder = Path('matches/20261220-011310-97d4a6')
    if not folder.is_dir():
        pytest.skip('Archive A is not installed')
    m = json.loads((folder/'manifest.json').read_text('utf8'))
    arena = Arena(m['map'])
    for i, p in enumerate(m['players']):
        off, on = (Brain(p['traits'], arena, m['seed']+71*i, v2=True,
                         trace=detail, match='fixed-input') for detail in (False, True))
        changes = []
        for r in read_trace(folder/(p['id']+'.gz')):
            obs = {k:r[k] for k in ('tic','self','visible','events','gone','feedback')}
            a, b = off.step(obs), on.step(obs)
            assert all(v==b[k] for k,v in a.items()), (p['id'],r['tic'])
            assert off.snapshot()==on.snapshot(), (p['id'],r['tic'])
            if any(b[k]!=r['brain'][k] for k in ('goal','target','focus','tactic')):
                changes.append(r['tic'])
            if p['id']=='P2' and r['tic']==175:
                print('P2 fixed input at 175', [(x['focus'],x['score'],x['terms'])
                                                for x in b['options'][:3]])
        print(p['id'], 'changed plans',len(changes),'first',changes[:1], 'final',b['drives'])


@pytest.mark.parametrize("legacy", [False, True])
def test_life_boundary_is_not_recovery(legacy):
    b = actor(config=Config(**{}) if legacy else None)
    b.step(frame(1, hp=5))
    died = b.step(frame(3, dead=True, hp=0, events=[dict(type="death")]))
    born = b.step(frame(39, life=2, hp=100, events=[dict(type="respawn")]))
    for kind in (SURVIVE, IMPROVE):
        assert (born["drives"][kind] < died["drives"][kind]) == legacy
    assert sum("重生后重新寻找" in j["text"] for j in born["journal"]) == 1
    assert not any("寻找交战机会" in j["text"] for j in born["journal"])
    hurt = b.step(frame(41, life=2, hp=50))
    healed = b.step(frame(43, life=2, hp=75))
    assert healed["drives"][SURVIVE] < hurt["drives"][SURVIVE]
    assert healed["drives"][IMPROVE] < hurt["drives"][IMPROVE]


def test_life_boundary_without_respawn_event_does_not_compare_bodies():
    b = actor()
    low = b.step(frame(1, hp=1))
    new = b.step(frame(39, life=2, hp=100, armor=50))
    for kind in (SURVIVE, IMPROVE):
        assert new["drives"][kind] == low["drives"][kind]
