"""Controlled observations for MindTrace. These tests do not drive a game."""
import json
from math import dist

import pytest

from mindtrace.brain import Brain, Config, FIGHT, RESTOCK, SEEK, NAMES
from mindtrace.memory import Memory


class Court:
    points = [(100, 50), (-80, 60), (400, 0)]
    distance = staticmethod(dist)

    @staticmethod
    def visible(a, b):
        return True

    @staticmethod
    def clear(a, b):
        return True


def actor(config=None, **traits):
    return Brain(dict(dict.fromkeys(NAMES, .5), **traits), Court(), 42, config=config)


def sight(key='P2', kind='enemy', x=220, y=0, **extra):
    f = dict(id=key, kind=kind, x=x, y=y, name=key, yaw=180, weapon=2)
    if kind=='enemy':
        f['injury']='健康'
    return dict(f, **extra)


PACK = sight('M1','medkit',name='医疗包')


def frame(tic=0, *vis, events=(), gone=(), **me):
    state = dict(id='P1', x=0, y=0, yaw=0, hp=100, armor=0, weapon=2, ammo=30,
                 weapons={'1':1, '2':30}, life=1, dead=False, frags=0, deaths=0)
    return dict(tic=tic, self=dict(state, **me), visible=list(vis), events=events,
                feedback='', gone=gone)


def score(output, tactic='攻击'):
    return next(x for x in output['options'] if x['tactic']==tactic)


def research_actor():
    return Brain(dict.fromkeys(NAMES, .5), Court(), 42, v2=True, trace=True)


def test_ammo_uses_compatible_reserve_even_with_fists_selected():
    b = research_actor()
    items = [sight('clip','ammo',weapon=2), sight('shell','ammo',weapon=3),
             sight('rocket','ammo',weapon=5), sight('duplicate','weapon',weapon=4)]
    result = b.step(frame(1,*items,weapon=1,ammo=-1,weapons={'1':-1,'4':103,'3':11}))
    needs = result['basis']['needs']
    assert needs == {'clip':0., 'shell':.5, 'rocket':0., 'duplicate':0.}


def test_improvement_changes_only_when_shortage_changes():
    b = research_actor()
    def observe(t, n):
        return b.step(frame(t, ammo=n, weapons={'1':-1,'2':n}))['drives']['改善']
    assert observe(1, 30) == observe(3, 29) == .5
    assert observe(5, 3) > .5


def test_remembered_waypoint_recalled_once_without_refreshing_sight():
    b = research_actor()
    b.step(frame(1,sight('S','weapon',100,weapon=3),sight('P2',x=88)))
    for t in (3,5):
        plan = b.step(frame(t,sight('P2',x=330)))
        assert plan['via'] == 'S' and plan['focus'] == 'P2'
        assert any('回忆 [S]' in s for s in plan['changes']) == (t == 3)
        assert b.memory.get('S').seen == 1


def test_full_health_pack_weak_attention_or_missed():
    scene = [sight(f'P{x}') for x in range(2, 7)]
    missed = actor().step(frame(0, *scene, PACK))
    assert missed['attention'][-1]['id'] == 'M1'
    assert missed['attention'][-1]['weight'] == 0
    assert all(s['id'] != 'M1' for s in missed['memory'])
    brain = actor()
    for i in range(12):
        brain.memory.observe(sight(f'Q{i}','armor'), -1000, 1, True)
    # Four familiar enemies already occupy the queue
    for f in scene[:4]:
        brain.memory.observe(f,-1,1,True)
    weak = brain.step(frame(0, *scene[:4], PACK))
    assert weak['attention'][-1]['weight'] == 10
    assert weak['memory'][8]['id'] == 'M1'
    assert not any(c['target']=='M1' for c in weak['options'])


@pytest.mark.parametrize('recall', [False,True])
def test_only_recall_prevents_loss(recall):
    m = Memory()
    for i in range(12):
        m.observe(sight(f'Q{i}'),i,1,True)
    m.observe(PACK,12,10,True)
    s=m.get('M1')
    assert m.recent.index(s)==9
    for _ in range(100):
        m.get('M1').summary(13)
    assert m.recent.index(s)==9
    if recall:
        m.recall('M1',14)
        assert m.recent.index(s)==4
    for i in range(3):
        m.observe(sight(f'R{i}'),15+i,1,True)
    assert s.seen==12
    if recall:
        assert m.recent.index(s)==7
    else:
        assert m.get('M1') is None
        assert '遗忘 [M1]' in m.changes[-1]


def test_repeated_encounters_and_l2_pressure():
    b=actor(Config(depth=1))
    for t in range(100):
        out=b.step(frame(t, PACK))
    assert out['memory'][0]['count']==1
    assert out['memory'][0]['seen']==99
    assert out['experience']==[]
    for i in (120,150):
        out=b.step(frame(i,PACK))
    assert out['experience'][0]['id']=='M1'
    assert out['experience'][0]['count']==3
    for i in (180,210,240):
        out=b.step(frame(i,sight()))
    assert out['experience'][0]['id']=='P2'
    assert len(out['experience'])==1
    assert any('二级遗忘' in c for c in out['changes'])


def test_active_recall_and_refutation():
    b=actor()
    b.step(frame(0,PACK))
    first=b.step(frame(18,hp=18))
    assert first['goal']==RESTOCK
    assert first['memory'][0]['recalled']==18
    assert first['memory'][0]['seen']==0
    again=b.step(frame(20,hp=18))
    assert again['memory'][0]['recalled']==18
    assert again['memory'][0]['confidence'] < first['memory'][0]['confidence']
    assert not b.step(frame(21,hp=18,gone=['M1']))['memory']


def test_secondary_threat_without_abandoning_commitment():
    b=actor(persistence=.99,vigilance=.98)
    a=b.step(frame(0,sight()))
    assert a['goal']==FIGHT
    check=b.step(frame(2,sight('P3', x=105, y=64)))
    assert (check['goal'],check['target'],check['tactic'],check['focus'])==(FIGHT,'P2','检查','P3')
    assert next(m for m in check['memory'] if m['id']=='P2')['seen']==0
    assert next(m for m in check['memory'] if m['id']=='P2')['detail'].endswith('朝向 180°')
    later=b.step(frame(5,sight('P3',x=105,y=64),hp=12))
    assert later['goal']!='消灭敌人' or later['target']!='P2'


def test_behind_hurt_checks_world_bearing_without_assigning_blame():
    b=actor()
    b.step(frame(0,sight()))
    impact = dict(type='hurt', yaw=180, source=None, name='爆炸', amount=53)
    e=b.step(frame(2,sight(),events=[impact], hp=47))
    assert e['tactic']=='检查' and e['look'][0]<0 and e['target']=='P2'
    assert b.memory.get('P2').taken==0
    after=b.step(frame(5, yaw=180,hp=47))
    assert after['tactic']!='检查'
    assert not b.memory.get('P2').taken


def test_overwatch_turns_back_to_exploration():
    b=actor(patience=1)
    b.step(frame(0,sight(x=240)))
    waiting=b.step(frame(3))
    assert waiting['look']==[240,0] and waiting['tactic']=='等待'
    assert '掩体' in waiting['reason']
    assert b.step(frame(300))['goal']==SEEK


def test_same_evidence_different_individuals_across_respawn():
    def play(**traits):
        b=actor(**traits)
        for life in range(1,4):
            b.step(frame(90*life,sight(),life=life))
            b.step(frame(90*life+2,events=[dict(type='hurt',source='P2',amount=100),
                                         dict(type='death',source='P2')],hp=0, dead=True, life=life))
        return b.step(frame(360, sight(), life=4))
    x=play(persistence=0)
    y=play(persistence=1)
    z=play(persistence=1,courage=1)
    assert score(y)['terms']['旧败']>score(x)['terms']['旧败']
    assert score(z)['terms']['风险']>score(y)['terms']['风险']
    assert score(z)['terms']['旧败']==score(y)['terms']['旧败']
    assert next(a for a in x['experience'] if a['id']=='P2')['danger']>.5
    assert actor().step(frame(0,sight()))['memory'][0]['danger']==.5


def test_json_trace_reproducible_and_recomputable():
    b=actor()
    samples=[frame(0,sight()), frame(2,sight('P3')),frame(4),frame(6,PACK,hp=4)]
    snapshots=[b.step(o) for o in samples]
    for out in snapshots:
        assert out['options'][0]['score']==max(c['score'] for c in out['options'])
        for c in out['options']:
            assert c['score']==pytest.approx(sum(c['terms'].values()))
    b=actor()
    assert json.dumps(snapshots,allow_nan=False)==json.dumps([b.step(o) for o in samples])
