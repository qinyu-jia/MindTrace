"""Coverage, denominators, identity and rounding for the read-only career report."""
import pytest

from mindtrace.growth import evaluate
from mindtrace.motives import KINDS
from tools.report_v3 import changes, lag1, link, player, rerank, summarize, transition


def test_direct_rerank_respects_historical_rounding_and_generation_order():
    options = [dict(order=1, terms={"基本": .1, "额外": .2, "意图·交战": .1}),
               dict(order=0, terms={"基本": .3})]
    assert rerank(options, False) is options[1]
    assert rerank(options, True) is options[0]
    options[0]["via"] = "medkit"
    assert rerank(options, False) is options[0]


def test_reversals_skip_unknown_and_neutral_distinguish_zero_floor_and_freeze():
    seq = [evaluate(.50, 1, 1, 0, 0), evaluate(.50, None, 1, 1, 1),
           evaluate(.50, 0, 0, 0, 0), evaluate(.50, 0, 1, 1, 1),
           evaluate(.0, 0, 1, 0, 1), evaluate(.0, 1, 1, 1, 0, policy="fixed")]
    transition(seq)
    counts = changes(seq)
    assert [e["reversed"] for e in seq] == [False, False, False, True, False, True]
    assert counts["evaluated"] == 5 and counts["neutral"] == 1
    assert counts["responded"] == 1 and counts["reverse"] == 2
    assert counts["clipped"] == counts["frozen"] == 1
    assert counts["stalled"] == 0


def test_lag_only_counts_adjacent_rounds_and_constant_is_undefined():
    seq = [dict(round=i, final=v) for i, v in [(1, .1), (2, .2), (3, .3), (5, .0)]]
    assert lag1(seq) == pytest.approx(1.)
    assert lag1([dict(round=i, final=.2) for i in range(10)]) is None
    assert lag1(seq[:2]) is None


def sample(round_id=1, seat="P1", initial=.15):
    m = dict(id=f"test{round_id}", career="c", model="v3-15", round=round_id, seed=1, step=2,
             first_tic=1, config={}, frames=2)
    p = dict(id=seat, uid="unique", name="test", frags=0, deaths=1, damage=0, approach_ratio=0)
    starts = dict.fromkeys(KINDS, initial)
    episode = dict(kind="杀戮", target="P4", outcome="亲手完成", reason="击杀回执", evidence={},
                   refs=[], gaps=[], start=dict(tic=1), end=dict(tic=3),
                   **evaluate(initial, 1., .5, .5, 0))
    ends = starts | {"杀戮": episode["after"]}
    frames = [dict(origin=dict(match=m["id"], uid=p["uid"], player=seat, tic=tic),
                   brain=dict(drives=data, episodes=eps, options=[]), tic=tic, events=[],
                   self=dict(dead=tic==3, life=1), submitted=tic==1)
              for tic, data, eps in [(1, starts, []), (3, ends, [episode])]]
    frames[1]["events"] = [
        dict(type="hit", source=None, tic=2, amount=5),
        dict(type="hit", source="P3", tic=2, amount=10, effective=0),
        dict(type="kill", source="P4", tic=2, contribution=0)]
    return m, p, dict(drives=starts), dict(drives=ends), frames


def test_dead_sample_updates_final_without_counting_as_live_or_merging_anonymous_hits():
    report = player(*sample())
    row = report["row"]
    assert row["live"] == row["submitted"] == 1 and row["multi"] == 0
    assert row["hit"] == 2 and row["hit_known"] == row["hit_effective"] == 1
    assert row["unnamed_hit_with_kill"] == row["kill_receipt"] == 1
    assert report["drives"]["杀戮"]["mean"] == .15 < report["drives"]["杀戮"]["final"]
    assert "event=0" in link(report["examples"][0], 8765)
    assert "episode=0" in link(report["examples"][1], 8765)


def test_round_switch_groups_by_uid_and_links_the_correct_seat():
    a = player(*sample(1, "P1"))
    b = player(*sample(2, "P3"))
    result = summarize([[a], [b]], [])
    assert len(result["people"]) == 4
    assert result["people"][0]["rounds"] == 2
    assert result["episodes"][1]["seat"] == "P3"
    assert result["drives"][1]["peak_tic"] == 3 and result["drives"][1]["peak_episode"] == 0


@pytest.mark.parametrize("corrupt", ["origin", "episode", "snapshot"])
def test_rejects_corrupted_trajectory(corrupt):
    m, p, before, after, frames = sample()
    if corrupt == "origin":
        frames[1]["origin"]["uid"] = "someone else"
    elif corrupt == "episode":
        frames[1]["brain"]["episodes"][0]["before"] = .50
    else:
        after["drives"] = dict.fromkeys(KINDS, .9)
    with pytest.raises(ValueError):
        player(m, p, before, after, frames)
