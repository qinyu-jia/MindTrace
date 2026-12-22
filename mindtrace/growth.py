"""Pure evaluation of *one* closed opportunity. All inputs in [0,1].

These are hypotheses, independent of event attribution and of the action scorer.
The fixed and alternative policies are offline controls, not player traits.
"""
from math import isfinite

POLICY = 'square-product/3'
PAIRED = 'square-product/2'
RATE = .006


def progress(hp, completed, *, linear=False):
    """Personal HP removed, normalized to one standard life. Unknown stays unknown."""
    if hp is None:
        return None
    if not isfinite(hp) or hp < 0:
        raise ValueError('invalid contribution')
    p = min(hp / 100., 1.)
    exponent = 1 if linear else 2
    return 1 - .5*(1-p)**exponent if completed else .8*p**exponent


def evaluate(before, reward, effort, participation, cost, policy=POLICY):
    if policy not in (POLICY, PAIRED, 'fixed', 'linear', 'additive', 'original'):
        raise ValueError('unknown growth policy')
    inputs = (before, effort, participation, cost)
    if not all(0 <= v <= 1 for v in inputs) or reward is not None and not 0 <= reward <= 1:
        raise ValueError('out of range')
    i = participation if effort else 0.
    rate = 0. if policy == 'fixed' else RATE
    p = f = score = 0.
    if reward is not None:
        base = reward * (.2 + effort)
        positive = base + .5*i*effort if policy == 'additive' else base*(1 + .5*i)
        f = i * effort * (1 - reward)
        room = 1 - before
        p = positive if policy == 'original' else .4 * positive
        score = (p - (f + cost)*room) * (1. if policy == 'original' else room)
    raw = before + rate*score
    after = max(0., min(raw, 1.))
    return dict(R=reward, E=effort, I=i, C=cost, F=f, P=p, score=score, rate=rate,
                before=before, raw=raw, after=after, policy=policy,
                clipped=raw != after, stalled=raw == before and rate*score != 0)
