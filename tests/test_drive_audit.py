"""Checks for the distinction between replayed evidence and alternate choices."""
from collections import Counter

import pytest

from tools.audit_experience import carry_step, inherited_points, rank, third_party
from tools.audit_drives import freeze
from mindtrace.motives import KILL, Motives


def test_inherited_fraction_decays_and_ends_at_identity_boundary():
    key = KILL, "P1"
    inherited = {key: .8}
    brain = dict(half_life=1, intents=[dict(kind=KILL,target="P1",strength=.55)],
                 journal=[dict(phase="意图", kind=KILL, id="P1", stimulus=.25)])
    carry_step(inherited, brain, 35, {})
    assert inherited[key] == pytest.approx(.3)
    option = dict(support=[dict(kind=KILL,target="P1",benefit=20)])
    assert inherited_points(option, inherited) == pytest.approx(1.5)
    brain["journal"] = [dict(phase="意图", kind=KILL, id="@old")]
    carry_step(inherited, brain, 2, {"old":"P1"})
    assert not inherited


def test_frozen_drive_still_allows_intent_decay_and_formation():
    m = Motives(.5)
    m.shift = freeze
    m.start(dict(tic=1), False)
    m.update(dict(self=dict(hp=100, armor=0, weapons={}, dead=False, life=1),
                  visible=[], events=[]), None, {}, set(), {})
    m.shift(KILL,.1,.8,"test")
    m.pulse(KILL,"P2",1.,"test")
    assert m.intents[KILL,"P2"].strength == .5
    m.start(dict(tic=36),False)
    assert 0 < m.intents[KILL,"P2"].strength < .5


def test_immediate_tie_preserves_generation_order():
    options = [dict(order=1,goal="A",terms={"收益":2,"意图·交战":1},score=3),
               dict(order=0,goal="B",terms={"收益":2},score=2)]
    stats = Counter()
    rank(options,stats,"")
    assert stats["flip"] == stats["goal"] == 1


def test_observer_join_requires_an_existing_pursuit_and_another_shooter():
    run = dict(goal="消灭敌人",match="test",seat="P1",target="P2",start=3,end=7)
    kills = {"test":[("P1","P2",5),("P3","P2",3),("P3","P2",7),("P3","P2",9)]}
    assert list(third_party([run],kills)) == [dict(run,killer="P3",death_sample=7)]
