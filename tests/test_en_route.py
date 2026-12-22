"""Controlled route comparisons without observer data or archived matches."""
from math import dist
from types import SimpleNamespace

from mindtrace.brain import Brain, Config, FIGHT, RESTOCK


def compare_routes(via, gain=27):
    direct = dict(goal=FIGHT, tactic='接近', focus='enemy', target='enemy',
                  look=[300,0], destination=[300,0], fire=True, why='test',
                  terms={'交火':30}, score=30)
    item = dict(goal=RESTOCK, destination=via, target='supply', terms={'补给':gain})
    state = SimpleNamespace(p=(0,0), arena=SimpleNamespace(distance=dist),
                            cfg=Config(en_route=True), risk=1, pressure=1,
                            options=[direct,item], detail=False)
    Brain._en_route(state)
    return state.options


def test_pickup_preserves_aim_and_direct_alternative():
    direct, _, combo = compare_routes([100,20])
    assert combo['score'] > direct['score']
    assert combo['destination'] == [100,20] and combo['via'] == 'supply'
    assert combo['look'] == direct['destination'] == [300,0]
    assert combo['target'] == combo['focus'] == 'enemy' and combo['fire']
    assert direct['terms'] == {'交火':30}
    assert combo['score'] == sum(combo['terms'].values())


def test_small_gain_can_lose_and_large_detours_are_excluded():
    direct, _, combo = compare_routes([100,50], gain=2)
    assert combo['score'] < direct['score']
    for via in ([-10,0], [10,0], [310,0], [150,160], [-100,0]):
        assert len(compare_routes(via)) == 2


def test_old_manifests_opt_out():
    assert not Config(**{}).en_route
