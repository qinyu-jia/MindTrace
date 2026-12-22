"""Two bounded, per-observer queues. Looking up evidence has no side effects."""
from __future__ import annotations

from dataclasses import dataclass, field
from math import exp


@dataclass
class Slot:
    id: str
    kind: str
    name: str
    seen: int | None
    fact: dict = field(default_factory=dict)
    count: int = 1
    recalled: int | None = None
    # Damage exchange is personal evidence. It cannot update visual evidence.
    taken: int = 0
    dealt: int = 0
    losses: int = 0
    wins: int = 0
    evidence: int | None = None
    tally_at: int | None = None
    # Immutable locators. A new position, a new encounter and a combat report
    # are three different kinds of evidence, even if they arrive together.
    origin: dict | None = None
    sight: dict | None = None
    exchange_ref: dict | None = None

    @property
    def danger(self):
        return (self.taken + 40 * self.losses + 60) / (
            self.taken + self.dealt + 40 * (self.losses + self.wins) + 120)

    def confidence(self, tic):
        if not self.fact:
            return 0.
        tau = {'enemy': 2.5, 'sound': 1.4, 'hurt': 1.2, 'death': 6.0}.get(self.kind, 11.)
        return exp(-max(0, tic - self.seen) / (35 * tau))

    def summary(self, tic, long=False):
        f = self.fact
        row = dict(id=self.id, name=self.name, kind=self.kind, seen=self.seen,
                   count=self.count, danger=round(self.danger, 3))
        if self.origin:
            row.update(origin=self.origin, sight=self.sight, exchange_ref=self.exchange_ref)
        info = []
        if self.kind == 'enemy':
            info.append(f'伤害交换 · 受 {self.taken} / 给 {self.dealt} · 负 {self.losses} / 胜 {self.wins}')
            row.update(taken=self.taken, dealt=self.dealt, losses=self.losses, wins=self.wins)
        if long:
            row['seen'] = max(self.seen, self.evidence or 0) if self.seen is not None else self.evidence
            if not info:
                info.append(f'独立经历 {self.count} 次')
        else:
            row.update(recalled=self.recalled, confidence=round(self.confidence(tic), 3),
                       x=f.get('x'), y=f.get('y'))
            if f.get('x') is not None:
                info.append(f"({f['x']:.0f}, {f['y']:.0f})")
            if self.kind == 'enemy' and f:
                info.append(f"{f.get('injury','未知')} · 武器 {f.get('weapon','?')}")
            if f.get('yaw') is not None:
                info.append(f"朝向 {f['yaw']:.0f}°")
        row['detail'] = ' · '.join(info)
        return row


class Memory:
    def __init__(self, capacity=12, depth=24, threshold=3):
        if capacity < 1 or depth < 1 or threshold < 2:
            raise ValueError('Invalid queue configuration')
        self.capacity, self.depth, self.threshold = capacity, depth, threshold
        self.recent: list[Slot] = []
        self.learned: list[Slot] = []
        self.changes: list[str] = []
        self.source = None
        self.record = None
        self.event = None

    def _change(self, s, text, before=None, after=None, level=1, phase='记忆'):
        self.changes.append(text)
        if self.record:
            self.record(phase, s.id, text, before=before, after=after, level=level,
                        event=self.event)

    def get(self, key):
        return next((s for s in self.recent if s.id == key), None)

    def history(self, key):
        return self.get(key) or next((s for s in self.learned if s.id == key), None)

    def invalidate(self, key, why):
        item = self.get(key)
        if item:
            i = self.recent.index(item)
            self.recent.pop(i)
            self._change(item, f'核销 [{key}] {item.name} · {why}', i + 1)

    def _insert(self, slot, index):
        i = min(len(self.recent), self.capacity - 1, max(0, index))
        self.recent.insert(i, slot)
        self._change(slot, f'写入 [{slot.id}] {slot.name} · 第 {i+1} 位', after=i+1)
        if len(self.recent) > self.capacity:
            old = self.recent.pop()
            self._change(old, f'遗忘 [{old.id}] {old.name} · 被新记忆挤出', self.capacity)

    def _consolidate(self, s):
        # A promoted slot can outlive its short record, but no stale position
        # is available through history unless it is also in the recent queue.
        if s.count < self.threshold:
            return
        old = next((x for x in self.learned if x.id == s.id), None)
        pos = None
        if old:
            pos = self.learned.index(old) + 1
            self.learned.remove(old)
        self.learned.insert(0, s)
        why = '刷新' if old else '晋升'
        self._change(s, f'二级{why} [{s.id}] {s.name} · {s.count} 次独立经历', pos, 1, 2)
        if len(self.learned) > self.depth:
            old = self.learned.pop()
            self._change(old, f'二级遗忘 [{old.id}] {old.name} · 长期未强化', self.depth, level=2)

    def observe(self, fact, tic, pos, independent):
        key = fact['id']
        slot = self.history(key)
        if slot is None:
            slot = Slot(key, fact['kind'], fact['name'], tic, dict(fact),
                        origin=self.source, sight=self.source)
            self._insert(slot, pos - 1)
            return slot
        first = not slot.fact and slot.seen is not None
        slot.sight = self.source
        slot.fact, slot.seen = dict(fact), tic
        previous = self.recent.index(slot)+1 if self.get(key) else None
        if not self.get(key):
            self._insert(slot, 0 if independent else pos - 1)
        elif independent:
            self.recent.remove(slot)
            self.recent.insert(0, slot)
        if independent and not first:
            # A recent damage exchange may belong to the same encounter.
            if slot.tally_at is None or tic - slot.tally_at >= 18:
                slot.count += 1
                slot.tally_at = tic
            self._change(slot, f'重遇 [{key}] {slot.name} · 置顶，经历 {slot.count} 次', previous, 1)
            self._consolidate(slot)
        return slot

    def recall(self, key, tic):
        s = self.get(key)
        if not s or s.recalled == tic:
            return
        i = self.recent.index(s)
        self.recent.insert(i // 2, self.recent.pop(i))
        s.recalled = tic
        self._change(s, f'回忆 [{key}] {s.name} · {i+1} → {i//2+1}，观察时间不变',
                     i+1, i//2+1, phase='回忆')

    def exchange(self, e, tic):
        key = e.get('source')
        if not key:
            return
        s = self.history(key)
        if not s:
            s = Slot(key, 'enemy', '选手 '+key, tic, origin=self.source)
            self._insert(s, 0)
        # Independent exchanges cannot be inflated by a burst of pellets.
        event = e['type']
        bout = event in ('hurt', 'hit')
        last = max((v for v in (s.evidence, s.seen if s.fact else None)
                    if v is not None), default=tic)
        if bout and tic - last >= 35:
            s.count += 1
            s.tally_at = tic
        s.evidence = tic
        if self.source:
            s.exchange_ref = dict(self.source, event=self.event)
        amount = e.get('amount') or 0
        if event == 'hurt':
            s.taken += amount
        elif event == 'hit':
            s.dealt += amount
        elif event == 'death':
            s.losses += 1
        elif event == 'kill':
            s.wins += 1
        self._change(s, f'经验 [{key}] 危险 {s.danger:.2f} · 受 {s.taken} / 给 {s.dealt} · 负 {s.losses} / 胜 {s.wins}')
        if event in ('death', 'kill'):
            s.count = max(s.count, s.losses+s.wins)
        if s.count >= self.threshold:
            self._consolidate(s)
