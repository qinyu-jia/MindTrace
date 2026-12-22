from types import SimpleNamespace as Record

from mindtrace.arena import Arena, perimeter
from mindtrace.body import Body
from mindtrace.senses import AbsenceTracker
from mindtrace.value import weigh, CONTACT


def test_partial_shared_face_and_hub_connectivity():
    walls = perimeter([(0, 0, 4, 4), (4, 1, 6, 3)])
    assert sum(abs(x-u)+abs(y-v) for x,y,u,v in walls) == 20
    hub = Arena("map04")
    assert len(hub.paths) == len(hub.nodes)**2 > 0


def test_look_away_interrupts_absence():
    memory = Record(recent=[Record(kind="medkit", id="m", fact=dict(x=90, y=0))])
    tracker = AbsenceTracker(3)
    arena = Record(visible=lambda a,b: True)

    def observe(yaw):
        return tracker.observe(memory, [], dict(x=0,y=0,yaw=yaw,dead=False), arena)[0]

    assert [observe(y) for y in (0,0,180,0,0,0)] == [[],[],[],[],[],["m"]]


def test_rocket_lane_and_reversal():
    me = dict(dead=False,x=0,y=0,vx=0,vy=0,yaw=0,weapon=5,ammo=3,weapons={"5":3})
    obs = dict(self=me,feedback="",visible=[],tic=99)
    plan = dict(fire=True,look=(350,0),destination=(350,0))
    for clear in (True,False):
        arena = Record(clear=lambda a,b: clear,route=lambda a,b: (350,[b]))
        body = Body(arena,v2=True,check_progress=True,rocket_guard=True)
        body.history.extend([(0,0)]*(body.history.maxlen-1)+[(50,0)])
        action, report = body.execute(obs, plan, 2)
        assert bool(action[0]) == clear
        assert "脱困" not in report["move"]


def test_precision_is_versioned():
    motives = Record(intents={(CONTACT,None):Record(strength=.5)})
    for precise, expected in ((False,.1),(True,.125)):
        terms = {"探索":1}
        weigh(motives, terms, None, None, False, False, precise=precise)
        assert terms["意图·"+CONTACT] == expected
