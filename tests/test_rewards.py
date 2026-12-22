"""Synthetic invariants and documented counterexamples for V3 candidates."""
import pytest

from tools.audit_rewards import CASES, components, effects, reward, step, scale_check


@pytest.mark.parametrize("curve", ["linear", "square"])
def test_progress_and_completion_are_distinct(curve):
    for killed in (True, False):
        values = [reward(i/100,killed,curve) for i in range(101)]
        assert values == sorted(values)
        assert values[-1] == (1 if killed else .8)
    for i in range(101):
        assert reward(i/100,True,curve) > reward(i/100,False,curve)
    with pytest.raises(ValueError):
        reward(1.1,True,curve)


def test_partial_kill_and_genesis():
    assert reward(.05,True,"square") == pytest.approx(.54875)
    for key in ("accidental", "idle"):
        terms = effects(CASES[key],"square","multiply")
        assert (step(0.,terms,.003)>0) == (key=="accidental")


def test_no_return_and_unintended_self_reinforcement():
    a,b = [effects(CASES["futile"],"square",m) for m in ("add","multiply")]
    assert step(.9,a,.003) > .9 > step(.9,b,.003)
    assert components(CASES["futile"],"square","multiply")[2] == 0


def test_resistance_cannot_reverse_an_already_positive_zero_score():
    for key in "DE":
        pos,neg = effects(CASES[key],"square","multiply")
        assert pos > neg > 0
        assert step(1.,(pos,neg),.003) == 1.


def test_scale_is_not_learning_rate():
    rows = [r for r in scale_check() if r["start"]==.15 and r["curve"]=="square"
            and r["mode"]=="multiply" and r["scale"]==.5]
    assert len(rows)==3
    assert all(r["s_D"] < 0 < r["s_E"] for r in rows)
