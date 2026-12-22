"""Semantic fixtures use the same private input interface as match playback."""
import pytest

from mindtrace import career
from mindtrace.growth import evaluate, progress
from mindtrace.motives import Motives, CONTACT, IMPROVE, KILL, SURVIVE
from mindtrace.pursuit import Pursuits, gains
from mindtrace.settings import DEFAULT


class Trial:
    def __init__(self, model='v3-15'):
        self.m = Motives(.5, model=model)
        self.p = Pursuits(self.m)
        self.t = -2
        self.step()

    def step(self, *events, dt=2, hp=100, seen=True, life=1, final=False, weapons=None, gone=()):
        self.t += dt
        m = self.m
        m.start(dict(tic=self.t, life=life, player='P1', match='fixture'), True)
        for kind in m.drives:
            m.drive_sources.setdefault(kind, m.source)
        self.me = dict(hp=hp, armor=0, weapon=2, weapons=weapons or {'2':50}, dead=hp<=0,
                       life=life, x=self.t, y=0)
        self.p.observe(dict(self=self.me, final=final, gone=gone,
            visible=[dict(kind='enemy', id='P2')] if seen else [],
            events=[dict(tic=self.t-1, **ev) for ev in events]))
        return self.p.episodes

    def act(self, *, attack=True, route=None, via=False, escape=False, move=False, supported=True):
        terms = {'安全':1} if escape else {'交火':1}
        entries = {}
        if route:
            entries[route] = (dict(id=route,kind=route,weapon=3 if route=='weapon' else 0),)
            if not via:
                terms = {'补给':1}
        support = []
        if supported:
            for kind in ([IMPROVE] if route and not via else [SURVIVE] if escape else [KILL, CONTACT]):
                key = route if kind == IMPROVE else 'P2'
                self.m.pulse(kind, key, 1., 'test')
                if (kind,key) in self.m.intents:
                    support.append(dict(kind=kind,target=key,points=1))
        plan = dict(terms=terms, focus='P2' if via or not route else route,
                    target='P2' if via or not route else route, tactic='接近' if not route or via else '拾取',
                    support=support)
        if via:
            plan['via'] = route
        self.p.commit(self.me, plan, 'P2', entries, [int(attack), int(move), 0],
                      {'move':'直达' if move else '停留'})


shot = dict(type='shot')
hurt = dict(type='hurt')
dead = dict(type='death')
kill = dict(type='kill',source='P2',contribution=100)
hit = dict(type='hit',source='P2',effective=40)


def one(es, kind):
    result, = [e for e in es if e['kind']==kind]
    return result


def test_reward_anchors_boundary_and_reversal():
    assert progress(5, True) == pytest.approx(.54875)
    assert progress(100, False) == .8
    assert progress(200, True) == 1
    assert progress(None, True) is None
    assert evaluate(0, 1, 0, 1, 0)['after'] > 0
    assert evaluate(0, 0, 1, 1, 1)['clipped']
    assert evaluate(1, 0, 1, 1, 1)['after'] == 1
    assert evaluate(.99, 0, 1, 1, 1)['after'] < .99
    for r,c in ((1,1), (progress(95,False),.35)):
        assert evaluate(.15,r,.9,.9,c)['score'] < 0 < evaluate(.9,r,.9,.9,c)['score']
    assert evaluate(.15, 1, 0, 1, 0)['I'] == 0
    assert evaluate(.5, None, 1, 1, 1)['score'] == 0
    assert evaluate(0, 1, 1, 1, 0, 'fixed')['after'] == 0


def test_order_and_opaque_hit():
    t = Trial()
    t.act()
    e = one(t.step(shot, dict(type='hit', source=None, amount=987), kill, seen=False), KILL)
    assert e['I'] == .15   # pre-decay
    assert e['evidence']['个人有效贡献（HP）']==100
    assert e['start']['tic']==0 and e['end']['tic']==2
    assert e['refs'][-2]['event_tic']==1
    assert t.step() == []
    t.act()
    e = one(t.step(dict(type='kill',source='P2')), KILL)
    assert e['R'] is None and e['before']==e['after']
    with pytest.raises(ValueError):
        t.step(dt=0)


def test_no_command_no_intent_bonus_and_blocked_attack():
    t = Trial()
    t.m.pulse(KILL,'P2',1,'test')
    t.act(attack=False)
    assert not t.step(final=True)
    e = one(t.step(kill), KILL)
    assert e['I']==e['E']==0 and e['after']>e['before']


def test_partial_no_double_count_and_no_hidden_respawn_join():
    t = Trial()
    t.act()
    t.step(shot,hit)
    t.act()
    t.step(shot,hit)
    t.step(seen=False)
    t.act()
    t.step(shot,hit)
    es=t.step(dead,hp=0)
    assert one(es,KILL)['R']==progress(80,False)
    assert one(es,CONTACT)['R']>0
    assert not t.step(life=2)
    e=one(t.step(dict(kill,contribution=5),life=2),KILL)
    assert e['R']==progress(5,True) and e['E']==0


def test_temporary_interruption_and_distinct_firefights():
    t = Trial()
    t.act()
    t.step(shot,hit)
    t.act(attack=False,move=True,route='medkit')
    t.step(hp=75)
    t.act(attack=False,move=True,route='medkit')
    assert one(t.step(hp=100),SURVIVE)['R']==1
    assert one(t.step(dt=36),CONTACT)['R']>0
    t.act()
    es=t.step(shot,dict(kill,contribution=80),final=True)
    assert one(es,CONTACT)['R']>0
    assert one(es,KILL)['R']==progress(80,True)
    assert not t.step(final=True)


def test_knowledge_and_lost_opportunities():
    t = Trial()
    t.act()
    t.step(shot,hit)
    assert not t.step(seen=False)
    es=t.step(dict(type='witnessed_death',source='P2'),seen=False)
    assert one(es,KILL)['R']==progress(40,False)
    assert one(es,KILL)['outcome']=='机会消失'
    t.act()
    es=t.step(shot,hit,final=True)
    assert one(es,KILL)['R'] is None
    assert (KILL,'P2') in t.m.intents


def test_shared_loss_and_missing_feedback():
    t = Trial()
    t.act()
    es=t.step(shot,hurt,dead,dict(type='hit',source=None),hp=0)
    assert one(es,KILL)['R'] is None
    assert sum(e['C'] for e in es)==1
    t.step(life=2)
    t.act(attack=False,escape=True,move=True)
    assert one(t.step(hurt,dead,life=2,hp=0),SURVIVE)['R']==0


def test_zero_birth_incidental_and_via_followthrough():
    t = Trial('v3-0')
    t.act(attack=False)
    e=one(t.step(weapons={'2':50,'3':8}),IMPROVE)
    assert e['after']>0 and e['I']==0 and e['E']==0
    t=Trial()
    t.act(attack=False,move=True,route='weapon')
    t.step()
    t.act(via=True,move=True,route='weapon')
    es=t.step(shot, weapons={'2':50,'3':8}, final=True)
    s=one(es,IMPROVE)
    assert s['start']['tic']==0 and s['evidence']['投入（刻）']==4
    assert s['I']==.075 and s['R']==1
    assert gains(dict(weapons={'2':0,'4':0},armor=0),
                 dict(weapons={'2':10,'4':10},armor=0))[2]=={'2':10}


def test_career_model_immutable(tmp_path):
    h,_=career.prepare(tmp_path,dict(DEFAULT,career='new',model='v3-0'))
    assert career.model_for({},h)=='v3-0'
    assert career.model_for({}, {})=='v2'
    with pytest.raises(ValueError):
        career.model_for({'model':'v2'},h)


def test_ambiguous_target_or_delayed_rocket_is_not_a_zero():
    for rocket in (False,True):
        t=Trial()
        if rocket:
            t.me['weapon']=5
        t.act(move=True,attack=rocket)
        es=t.step(shot,dead,hp=0)
        assert one(es,KILL)['R'] is None
        assert one(es,CONTACT)['R']>0
    t=Trial()
    t.act()
    assert one(t.step(shot,dead,hp=0),KILL)['R']==0.


def test_unknown_range_that_can_reverse_sign_is_censored():
    t=Trial()
    t.act()
    t.step(shot,dict(hit,effective=10),dt=30)
    t.act()
    t.step(dict(type='hit',source=None,amount=100),dt=10)
    e=one(t.step(dead,hp=0),KILL)
    assert e['evidence']['下界评价'] < 0 < e['evidence']['宽松上界评价']
    assert e['R'] is None and e['before']==e['after']


def test_recovery_and_fatal_withdrawal_are_distinct():
    t=Trial()
    t.act(move=True,attack=False,escape=True)
    t.step(hp=30)
    t.act(move=True,attack=False,route='medkit')
    es=t.step(hp=55)
    restoration=one(es,SURVIVE)
    assert restoration['I']==0 and any('医疗路线' in g for g in restoration['gaps'])
    assert one(t.step(dead,hp=0),SURVIVE)['outcome']=='受挫'
    assert not t.step(life=2)


@pytest.mark.parametrize('policy',['square-product/2','square-product/3'])
def test_career_keeps_its_attribution_revision(tmp_path,policy):
    h,_=career.prepare(tmp_path,dict(DEFAULT,career='new',model='v3-0'))
    assert h['growth']=='square-product/3'
    first=tmp_path/'round1'
    first.mkdir()
    h.update(id='round1',config={'growth':policy})
    career.publish(first,h,{p['uid']:{} for p in h['players']})
    request=dict(DEFAULT,career=h['career'],players=h['players'],growth='invented')
    header,_=career.prepare(tmp_path,request)
    assert header['growth']==policy
    assert career.careers(tmp_path)[0]['growth']==policy
