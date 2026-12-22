"""Per-seat loop. Inputs stop at the observation boundary, with or without a recording."""
from __future__ import annotations
import math

from .brain import Brain
from .growth import POLICY
from .body import Body
from .senses import vision, filter_events, AbsenceTracker


class Participant:
    def __init__(self, arena, manifest, index, identities, before, trace):
        self.seat = f"P{index+1}"
        self.role = manifest["players"][index]
        self.uid = identities[self.seat]
        self.arena = arena
        self.brain = Brain(self.role["traits"], arena, manifest["seed"] + index * 71,
                           v2=True, trace=trace, match=manifest["id"], identities=identities,
                           model=manifest.get("model", "v2"),
                           growth=manifest.get("growth", POLICY),
                           snapshot=before.get(self.uid))
        self.body = Body(arena, v2=True, check_progress=manifest.get("check_progress", False),
                         rocket_guard=manifest.get("rocket_guard", False))
        self.absences = AbsenceTracker(self.brain.cfg.absence_samples)
        self.fights = self.approach = 0
        self.range_sum = 0.

    def observe(self, state, me, world, events):
        visible = vision(state, me, world, self.arena)
        gone, counts = self.absences.observe(self.brain.memory, visible, me, self.arena)
        return dict(tic=state.tic, self=me, visible=visible,
                    gone=gone, absence=counts,
                    events=filter_events(me, visible, events, self.arena),
                    feedback=self.body.feedback(me))

    def decide(self, obs, step):
        plan = self.brain.step(obs)
        action, report = self.body.execute(obs, plan, step)
        if self.brain.learning and not obs.get("final"):
            self.brain.commit(action, report)
        if plan["fire"] and plan["look"]:
            me = obs["self"]
            self.fights += 1
            self.approach += int(plan["tactic"] == "接近")
            self.range_sum += math.dist((me["x"], me["y"]), plan["look"])
        return plan, action, report

    def result(self, state):
        totals = {k: state[k] for k in ("frags", "deaths", "hits", "damage")}
        return dict(**self.role, **totals, id=self.seat,
                    mean_distance=round(self.range_sum / max(self.fights, 1), 1),
                    approach_ratio=round(self.approach / max(self.fights, 1), 3))
