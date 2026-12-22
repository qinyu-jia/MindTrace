"""Private event contracts, plus optional WSL fixtures in temporary arenas."""
from contextlib import contextmanager
from pathlib import Path
import sys
import tempfile

import pytest

from mindtrace.arena import Arena
from mindtrace.senses import filter_events, truth_events


def observation(raw, *, who="P1", visible=("P2",)):
    world = [dict(slot=i, id=f"P{i}") for i in range(1, 4)]
    me = dict(id=who, x=20, y=0, yaw=0, dead=False)
    seen = [dict(kind="enemy", id=target) for target in visible]
    truth = truth_events(raw, world, [None]*3, 107, True)
    return filter_events(me, seen, truth, Arena(blocks=[]))


def event(kind, target=2, **extra):
    return dict(kind=kind, actor=1, target=target, tic=106, x=0, y=0, vx=20, vy=0,
                yaw=0, amount=120 if kind=="damage" else 0, **extra)


def test_same_tic_anonymous_damage_stays_anonymous_even_with_kill_feed():
    raw = [event("shot", 0), event("damage", effective=45),
           event("damage", 3, effective=20, splash=1), event("death", 3, contribution=126)]
    shot, named, hidden, kill = observation(raw)
    assert (shot["type"], shot["tic"], shot["source"]) == ("shot", 106, None)
    assert (named["source"], named["effective"]) == ("P2", 45)
    assert hidden["source"] is None and hidden["amount"] == 120 and "effective" not in hidden
    assert kill["source"] == "P3" and kill["contribution"] == 126 and "effective" not in kill
    assert all(not {"raw", "x", "target", "hp"} & e.keys() for e in (shot,named,hidden,kill))
    assert [e["type"] for e in observation(raw, who="P2")] == ["hurt"]
    pain, death = observation(raw, who="P3", visible=("P1",))
    assert pain["source"] is None and death["source"] == "P1"
    assert all(not {"effective", "contribution"} & e.keys() for e in (pain,death))


def test_v2_no_globally_inferred_credit_or_shots():
    raw = [event("fire", 0), event("damage"), event("death")]
    hit, kill = observation(raw)
    assert hit["type"] == "hit" and "effective" not in hit
    assert kill["type"] == "kill" and "contribution" not in kill
    sound, = observation(raw, who="P3")
    assert sound["type"] == "sound" and sound["source"] is None


@pytest.mark.parametrize("bad", [None, -1, True, 2.5, "100"])
def test_missing_is_distinct_from_zero(bad):
    hit, kill = observation([event("damage", effective=bad), event("death", contribution=bad)])
    assert "effective" not in hit and "contribution" not in kill
    hit, kill = observation([event("damage", effective=0), event("death", contribution=0)])
    assert hit["effective"] == kill["contribution"] == 0
    assert "effective" not in observation([event("damage", effective=121)])[0]


def test_no_self_credit_or_private_broadcast_to_bystanders():
    raw = [event("damage", 1, effective=100, splash=1), event("death", 1, contribution=100)]
    assert observation(raw, who="P2") == []
    suicide = observation(raw)
    assert [e["type"] for e in suicide] == ["hurt", "death"]
    assert all(e["source"] is None and "contribution" not in e for e in suicide)


def test_v3_refuses_fallback(tmp_path, monkeypatch):
    pytest.importorskip("vizdoom")
    from mindtrace import simulation
    monkeypatch.setattr(simulation, "V3", tmp_path/"absent")
    with pytest.raises(RuntimeError, match="V3"):
        simulation.Simulation(tmp_path, 2, 42, v3=True)


def test_observer_rejects_stale_credit_and_anonymous_disclosure():
    from tools.audit_engine_v3 import Audit
    audit = Audit()
    for life in (1, 2):
        # Even when the private receipt matches a bad raw receipt, an
        # independent accumulation must reject the previous victim's life.
        tic = 100*life
        world = [dict(id="P1", slot=1, dead=False, life=1, hp=100, weapon=2, ammo=50),
                 dict(id="P2", slot=2, dead=True, life=life, hp=0, weapon=2, ammo=50)]
        raw = [event("damage", effective=100), event("death", contribution=100*life)]
        for index, e in enumerate(raw):
            e.update(tic=tic, seq=2*(life-1)+index+1)
        truth = truth_events(raw,world,[None,None],tic,True)
        views = {p["id"]:dict(self=p, events=observation(raw, who=p["id"], visible=()),
                              visible=[], submitted=False, action=[0], tic=tic) for p in world}
        if life==2:
            views["P1"]["events"][0]["effective"] = 100
        audit.sample(dict(world=world, truth=truth, tic=tic), views)
        if life==1:
            assert not audit.errors
    assert set(audit.errors) == {"life_credit", "unlicensed_effective", "private_feedback_mismatch"}


requires_engine = pytest.mark.skipif(
    sys.platform != "linux" or not (Path(__file__).resolve().parents[1]/"engine/bin/vizdoom-v3").is_file(),
    reason="The live probes use the Linux custom engine",
)


@contextmanager
def arena_probe(spawns, items):
    from mindtrace.simulation import Simulation
    from tools.probe_engine_v2 import Fixture
    with tempfile.TemporaryDirectory(prefix="mt-credit-") as tmp:
        path = Path(tmp)
        arena = Arena("map03", blocks=[])
        arena.build(path/"arena.wad", spawns=spawns, items=items)
        with Simulation(path, len(spawns), 42, v3=True, distinct=True) as sim:
            yield Fixture(sim, arena, spawns)


@requires_engine
def test_engine_individual_credit_through_armor():
    spawns = [(-360,0,0), (0,0,180), (360,0,180)]
    with arena_probe(spawns, [(0,0,2018)]) as w:
        first, victim, second = w.slots
        total, shots, assist = 0, 0, 0
        for step in range(270):
            before = w.world[victim]["hp"]
            actions = w.idle()
            actions[victim][1] = int(step==1)  # activate armor pickup
            actions[first][0] = int(step==10)
            actions[second][0] = int(step>20)
            w.step(actions)
            hits = [e for e in w.truth if e["type"]=="damage"]
            assert before - w.world[victim]["hp"] == sum(e["raw"]["effective"] for e in hits)
            for hit in hits:
                if hit["actor"] == w.world[second]["id"]:
                    total += hit["raw"]["effective"]
                else:
                    assist += hit["raw"]["effective"]
            shots += sum(e["type"]=="shot" for e in w.views[second]["events"])
            if w.world[victim]["dead"]:
                break
        kill, = (e for e in w.views[second]["events"] if e["type"]=="kill")
        assert assist > 0 and total+assist == 100
        assert kill["contribution"] == total and w.world[victim]["armor"] < 100
        assert shots == 50-w.world[second]["ammo"]


@requires_engine
def test_engine_rocket_rewritten_owner_after_respawn():
    # A fires a long-range rocket. C kills A before it lands on B.
    spawns = [(-840,0,0), (1080,0,180), (-1080,0,0)]
    with arena_probe(spawns, [(-840,0,2003),(-1080,0,2003)]) as w:
        a, b, c = w.slots
        kills = []
        for step in range(125):
            actions = w.idle()
            for slot, when in ((a,55),(c,58)):
                actions[slot][1] = int(step==1)
                actions[slot][8] = int(step<=when)
                actions[slot][0] = int(step==when)
            w.step(actions)
            for slot in (a,c):
                for e in w.views[slot]["events"]:
                    if e["type"] == "kill":
                        kills.append((slot,w.world[slot]["life"],e["source"],e.get("contribution")))
        assert kills == [(c,1,w.world[a]["id"],100), (a,2,w.world[b]["id"],None)]
        damage = [e for e in w.raw if e["kind"]=="damage" and e["target"]==w.world[a]["slot"]]
        assert sum(e["amount"] for e in damage) >= 100
        assert sum(e["effective"] for e in damage) == 100
