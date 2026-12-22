import gzip
import json

import pytest
from mindtrace import career, server
from mindtrace.archive import TraceWriter, save
from mindtrace.replay import catalog_entry, stream
from mindtrace.settings import DEFAULT


def test_map_only_career_can_be_followed_without_first_person_footage(tmp_path):
    save(tmp_path / "manifest.json", dict(trace=True, video=False, career="series", distinct_starts=True))
    assert catalog_entry(tmp_path)["video"] is False


def test_catalog_preserves_snapshots_and_flags_old_starts(tmp_path):
    manifest = dict(trace=True, video=True, career="example")
    save(tmp_path / "manifest.json", manifest)
    drives = {"杀戮": .63}
    save(tmp_path / "after.json", {"abc": {"drives": drives, "memory": ["private"]}})
    with gzip.open(tmp_path / "observer.gz", "wt") as f:
        json.dump({"full": {"world": [{"id": "P1", "dead": True},
                                      {"id": "P2", "dead": False}]}}, f)
    item = catalog_entry(tmp_path)
    assert item["initial_deaths"] == ["P1"]
    assert item["final_drives"] == {"abc": drives}
    assert json.loads((tmp_path / "manifest.json").read_bytes()) == manifest


def first_round(home):
    m, before = career.prepare(home, dict(DEFAULT, career="new"))
    assert before == {}
    m["id"] = "first"
    folder = home / m["id"]
    folder.mkdir()
    career.publish(folder, m, {p["uid"]: {"mind": i} for i,p in enumerate(m["players"])})
    return m


def test_seats_are_not_people(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "HOME", tmp_path)
    first = first_round(tmp_path)
    request = dict(DEFAULT, career=first["career"], players=[
        dict(uid=p["uid"], name="不能换人", traits={}) for p in reversed(first["players"])])
    spec = server.validate(request)
    assert spec["players"] == list(reversed(first["players"]))
    second, before = career.prepare(tmp_path, spec)
    uid = second["players"][0]["uid"]
    assert before[uid]["mind"] == 3
    before[uid]["mind"] = 9
    assert career.prepare(tmp_path, spec)[1][uid]["mind"] == 3
    assert second["round"] == 2
    request["players"][0] = request["players"][1]
    with pytest.raises(ValueError):
        server.validate(request)
    assert career.prepare(tmp_path, DEFAULT)[1] == {}


def test_atomic_commit_and_stale_workers(tmp_path):
    m = first_round(tmp_path)
    spec = dict(DEFAULT, players=m["players"], career=m["career"], previous="first")
    for key in ("winner", "stale"):
        (tmp_path / key).mkdir()
    second, minds = career.prepare(tmp_path, spec)
    with pytest.raises(ValueError, match="不完整"):
        career.publish(tmp_path / "stale", dict(second, id="stale"), {})
    assert career.latest(tmp_path, m["career"])["id"] == "first"
    career.publish(tmp_path / "winner", dict(second, id="winner"), minds)
    with pytest.raises(ValueError, match="结算"):
        career.publish(tmp_path / "stale", dict(second, id="stale"), minds)
    # Failure between committing a slot and publishing its public name.
    (tmp_path / "winner" / "manifest.json").rename(tmp_path / "winner" / "completed.json")
    career.recover(tmp_path)
    assert (tmp_path / "winner" / "manifest.json").is_file()
    assert not (tmp_path / "stale" / "manifest.json").exists()
    assert career.careers(tmp_path)[0]["matches"] == ["first","winner"]
    with pytest.raises(ValueError, match="前进"):
        career.prepare(tmp_path, spec)


def test_removed_fields_and_alignment(tmp_path):
    save(tmp_path / "manifest.json", dict(first_tic=1, frames=2, step=2))
    def write(who, frames):
        writer = TraceWriter(tmp_path / (who + ".gz"))
        for frame in frames:
            writer.add(frame)
        writer.close()

    write("P1", [dict(tic=tic, self={"id":"P1"}, brain=b) for tic,b in
                 [(1, dict(goal="test", extra="v")), (3, dict(goal="test"))]])
    write("observer", [dict(tic=i, world=[], truth=[], brain={"secret":True}) for i in (1,3)])
    packet = json.loads(gzip.decompress(stream(tmp_path,"P1")))
    assert packet[-1]["brain"] == {"goal":"test"}
    for tics in ((1,4), (1,)):
        write("observer", [dict(tic=i, world=[], truth=[]) for i in tics])
        with pytest.raises(ValueError):
            stream.__wrapped__(tmp_path,"P1")


def test_v2_same_tic_wrong_world_rejected(tmp_path):
    save(tmp_path / "manifest.json", dict(schema=2, first_tic=1, frames=1, step=2,
                                         id="round", players=[dict(uid="echo")]))
    identity = dict(match="round", player="P1", life=1, tic=1, uid="echo")
    person = dict(id="P1", life=1, hp=70)
    for who, row in (("P1", dict(origin=identity, self=person)),
                     ("observer", dict(world=[dict(person, hp=50)], truth=[]))):
        writer = TraceWriter(tmp_path / (who + ".gz"))
        writer.add(dict(row, tic=1))
        writer.close()
    with pytest.raises(ValueError, match="个人状态"):
        stream(tmp_path, "P1")


@pytest.mark.parametrize("value", ["../not-a-career", "", 7, [], {}])
def test_unsafe_career_id(value):
    with pytest.raises(ValueError):
        server.validate(dict(DEFAULT, career=value))
