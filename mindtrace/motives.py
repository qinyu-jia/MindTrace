"""Four changing drives and bounded commitments. No access to world state."""
from dataclasses import dataclass

KILL, SURVIVE, CONTACT, IMPROVE = '杀戮', '求生', '交战', '改善'
KINDS = (KILL, SURVIVE, CONTACT, IMPROVE)


def reinforce(strength, stimulus):
    return strength + (1. - strength) * stimulus


def half_life(persistence):
    return 2. * 2 ** (4 * persistence)


@dataclass
class Intent:
    kind: str
    target: str | None
    strength: float
    origin: dict
    last: dict
    drive_source: dict

    def export(self):
        return dict(kind=self.kind, target=self.target, strength=self.strength,
                    origin=self.origin, last=self.last, drive_source=self.drive_source)


class Motives:
    """Only genuine new events can reinforce a commitment.

    Drives move part-way toward bounded event-dependent targets. We use a
    common initial condition, not a baseline each person must return to.
    """
    def __init__(self, persistence, *, shortage_changes=False, model='v2'):
        self.shortage_changes = shortage_changes
        self.model = model
        self.drives = dict.fromkeys(KINDS, {'v2': .5, 'v3-15': .15, 'v3-0': 0.}[model])
        self.intents = {}
        self.half_life = half_life(persistence)
        self.previous_tic = None
        self.previous_needs = {}
        self.previous_state = None
        self.previous_life = None
        self.match_origin = None
        self.journal = None
        self.drive_sources = {}
        self.elapsed = 0

    def emit(self, phase, key, text, **data):
        if self.journal is None:
            return
        order = len(self.journal)
        self.journal.append(dict(phase=phase, id=key, order=order, text=text, **data))

    def start(self, source, detailed):
        self.source = source
        self.journal = [] if detailed else None
        tic = source['tic']
        if self.previous_tic is not None:
            self.elapsed = tic - self.previous_tic
            if self.elapsed < 0:
                raise ValueError('脑内时钟不能倒退')
            decay = .5 ** (self.elapsed / (35 * self.half_life))
            for intent in list(self.intents.values()):
                intent.strength *= decay
                if intent.strength < .01:
                    self.end(intent.kind, intent.target, '自然消退')
        elif self.match_origin:
            self.emit('记忆', None, '延续人物经历与未完成的对人意图，清除旧地图事实与即时威胁',
                      source=self.match_origin)
        else:
            self.emit('欲望', None, f'新个体 · 四项初值均为 {self.drives[KILL]:.0%}')
        self.previous_tic = tic

    def shift(self, kind, goal, rate, why, event=None):
        # The old direct event updates and the episode learner are exclusive.
        if self.model != 'v2':
            return
        old = self.drives[kind]
        new = self.drives[kind] = old + rate * (goal - old)
        if self.journal is not None and new != old:
            self.emit('欲望', None, f'{kind} {old:.1%} → {new:.1%} · {why}',
                      kind=kind, before=old, after=new, event=event, goal=goal, rate=rate,
                      source=self.drive_sources.get(kind))
        if new != old:
            self.drive_sources[kind] = self.source

    def pulse(self, kind, key, relevance, why, event=None):
        stimulus = self.drives[kind] * relevance
        if not stimulus:
            return
        previous = self.intents.get((kind, key))
        old = previous.strength if previous else 0.
        new = reinforce(old, stimulus)
        last = self.source
        if self.journal is not None:
            target = f' [{key}]' if key else ''
            self.emit('意图', key, f'{kind}{target} {old:.1%} → {new:.1%} · {why}',
                      kind=kind, before=old, after=new, event=event,
                      stimulus=stimulus, drive=self.drives[kind], relevance=relevance,
                      source=self.drive_sources.get(kind))
        self.intents[kind, key] = Intent(kind, key, new, previous.origin if previous else last,
                                         last, self.drive_sources[kind])

    def end(self, kind, key, why):
        old = self.intents.pop((kind, key), None)
        if old and self.journal is not None:
            self.emit('意图', key, f'{kind} [{key or "未指定"}] · {why}',
                      kind=kind, before=old.strength, after=0.)

    def process_event(self, event, index, memory, me):
        key, typ = event.get('source'), event['type']
        if key == me['id'] or not memory.history(key):
            key = None
        if typ == 'hurt':
            scale = min(1., (event.get('amount') or 0)/100.)
            self.shift(SURVIVE, .95, scale*.55, '受伤', index)
            self.pulse(SURVIVE, key, scale, '可归属伤害' if key else '来源未知', index)
        elif typ == 'death':
            self.shift(SURVIVE, .95, .2, '阵亡', index)
            if key:
                self.pulse(KILL, key, 1., '确认击杀者', index)
        elif typ == 'hit':
            self.shift(KILL, .85, min(.3, (event.get('amount') or 0)/250.), '命中反馈', index)
        elif typ == 'kill':
            self.shift(KILL, .15, .35, '完成击杀', index)
            if key:
                for kind in (KILL, CONTACT, SURVIVE):
                    self.end(kind, key, '确认击杀')
        elif typ == 'respawn':
            self.pulse(CONTACT, None, 1., '重生后重新寻找', index)
        elif typ == 'witnessed_death' and key and self.model != 'v2':
            for kind in (KILL, CONTACT, SURVIVE):
                self.end(kind, key, '亲眼确认对手阵亡')

    def update(self, obs, memory, entries, encounters, needs, *, life_baseline=False):
        me = obs['self']
        if self.previous_state is None:
            for kind in KINDS:
                self.drive_sources.setdefault(kind, self.source)
            self.pulse(CONTACT, None, 1., '寻找交战机会')
        for index, event in enumerate(obs['events']):
            self.process_event(event, index, memory, me)

        # Prefer the largest available reserve. Switching weapons alone is
        # not evidence that ammunition has been spent or recovered.
        reserve = max((n for w, n in me['weapons'].items() if str(w) != '1'), default=0)
        state = (me['hp'], me['armor'], reserve)
        # Spawn equipment and HP are not gains earned by the previous body.
        comparable = not life_baseline or self.previous_life == me['life']
        if self.model == 'v2' and not me['dead'] and self.previous_state is not None and comparable:
            old_hp, old_armor, old_ammo = self.previous_state
            if me['hp'] + me['armor'] > old_hp + old_armor:
                self.shift(SURVIVE, .2, .25, '生命或护甲增加')
            if reserve != old_ammo or me['hp'] != old_hp:
                shortage = max(0., 1 - min(reserve/22, me['hp']/100, 1.))
                old_shortage = max(0., 1 - min(old_ammo/22, old_hp/100, 1.))
                if not self.shortage_changes or shortage != old_shortage:
                    reason = '补给缺口变化' if self.shortage_changes else '生命或最大弹药储备变化'
                    self.shift(IMPROVE, .15 + .8 * shortage, .2, reason)
        if not me['dead']:
            self.previous_state = state
            self.previous_life = me['life']

        # Apply contact once for the scene, independently of enemy count.
        if any(f['kind'] == 'enemy' and k in encounters for k, (f, _, _) in entries.items()):
            self.shift(CONTACT, .18, .15, '发生独立接触')
        if not me['dead'] and not any(f['kind']=='enemy' for f in obs['visible']):
            # Integral over simulated time, not over the number of reads.
            if self.elapsed:
                self.shift(CONTACT, .85, 1-.5**(self.elapsed/350.), '视野内无对手')

        for key, (fact, attention, confidence) in entries.items():
            if not memory.get(key):
                continue
            if fact['kind'] == 'enemy' and key in encounters:
                self.pulse(KILL, key, 1., '独立目击')
                self.pulse(CONTACT, key, 1., '独立目击')
                self.pulse(SURVIVE, key, memory.get(key).danger, '已知危险')
            elif key in needs:
                previous = self.previous_needs.get(key, 0.)
                if needs[key] and (key in encounters or previous == 0.):
                    why = '记忆线索与当前需求' if attention['source']=='记忆' else '发现可用补给'
                    self.pulse(IMPROVE, key, confidence * needs[key], why)
                self.previous_needs[key] = needs[key]

        # Intent is not a third memory queue. Only people can have a motive
        # without a remembered place. Old supply coordinates cannot survive L1.
        self.previous_needs = {k:n for k,n in self.previous_needs.items() if memory.get(k)}
        for kind, key in list(self.intents):
            if key is not None and not memory.history(key):
                self.end(kind, key, '不再记得对象')
            elif kind == IMPROVE and (not memory.get(key) or needs.get(key) == 0.):
                self.end(kind, key, '位置失效或需求解除')

    def summary(self):
        data = dict(drives=self.drives.copy(), drive_sources=self.drive_sources.copy(),
                    intents=[x.export() for x in self.intents.values()],
                    half_life=self.half_life)
        if self.journal is not None:
            data['journal'] = self.journal
        return data
