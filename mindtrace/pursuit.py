"""Online attribution. Only private observations and previously submitted commands.

One hunt per opponent, one firefight, one withdrawal and one supply route.
No archive scans, observer data, retrospective aiming or invented item events.
"""
from dataclasses import dataclass, field, replace
from math import dist

from .growth import evaluate, progress, POLICY
from .motives import KILL, CONTACT, SURVIVE, IMPROVE

QUIET = 35  # engine tics without engagement, or without renewed threat
RISK = ('风险', '暴露', '额外暴露', '进逼', '交火中断')
TIME = ('耗时', '到达', '绕行耗时', '追击延误')


@dataclass
class Segment:
    kind: str
    target: str | None
    start: dict
    links: dict = field(default_factory=dict)
    evidence: dict = field(default_factory=dict)
    gaps: set = field(default_factory=set)
    ticks: int = 0
    weighted: float = 0.
    loss: int = 0
    cost: float = 0.
    last: int = 0
    shots: int = 0
    damage: int = 0
    chain: int = 0
    anonymous: bool = False
    possible: int = 0
    armed: bool = False
    aligned: bool = False
    rocket: bool = False
    quiet: int = 0

    def work(self, command, dt, loss, hurt):
        ref, choice = command.ref, command.choice
        self.ticks += dt
        self.last = ref['tic'] + dt
        self.loss += loss
        self.cost += loss/command.shares
        if loss:
            self.links['同期生命下降'] = hurt
        if '首次提交' not in self.links:
            self.links['首次提交'] = ref
            terms = choice['terms']
            self.evidence.update({
                '首次动作': choice['tactic'], '首次攻击指令': int(command.attack),
                '预期风险项（分）': sum(terms.get(k, 0.) for k in RISK),
                '时间与延误项（分）': sum(terms.get(k, 0.) for k in TIME)})
        self.links['末次提交'] = ref
        part = command.support.get(self.kind)
        if part and part.kind == self.kind and (part.target in (None, self.target)
                or self.kind in (CONTACT, SURVIVE)):
            self.weighted += dt * part.strength
            self.links.setdefault('支持这次行动', ref)
            self.links.setdefault('意图形成', dict(part.origin, id=part.target, kind=part.kind))
            self.links.setdefault('当时意图依据', dict(part.last, id=part.target, kind=part.kind))
            self.links.setdefault('当时欲望依据', part.drive_source)


@dataclass
class Command:
    ref: dict
    me: dict
    choice: dict
    support: dict
    attack: bool
    moving: bool
    enemy: str | None
    item: dict | None
    shares: int = 1


def gains(old, me):
    """A weapon unlock is distinct from a refill. Count the shared bullet pool once."""
    prev, now = old['weapons'], me['weapons']
    unlocked = [k for k, n in now.items() if n > 0 and k not in prev]
    restored = [k for k, n in now.items() if n > 0 and prev.get(k) == 0]
    pools = {}
    for k, n in now.items():
        if k in prev and n > prev[k]:
            pool = '2' if k == '4' else k
            pools[pool] = max(pools.get(pool, 0), n - prev[k])
    armor = max(0, me['armor'] - old['armor'])
    return unlocked, restored, pools, armor


class Pursuits:
    def __init__(self, motives, policy=POLICY):
        self.m = motives
        self.policy = policy
        self.conservative = policy == POLICY
        self.pending = None
        self.hunts = {}
        self.bout = self.escape = self.route = None
        self.episodes = []
        self.last_seen = None
        self.triggers = {}

    def commit(self, me, choice, enemy, entries, action, report):
        # A shot request can be blocked. Dodge, unsticking and idle braking
        # are not evidence of working towards a selected destination.
        if self.pending:
            raise ValueError('重复提交')
        moving = report['move'].startswith(('直达', '沿路径')) and bool(action[1] or action[2])
        # Intent.strength decays in place on the next observation.
        support = {s['kind']: replace(self.m.intents[s['kind'], s['target']])
                   for s in choice['support'] if s['points'] > 0}
        key = choice.get('via') or (choice['focus'] if '补给' in choice['terms'] else None)
        item = entries[key][0] if key in entries else None
        aim = choice['focus'] if '交火' in choice['terms'] else enemy
        self.pending = Command(self.m.source, me, choice, support, bool(action[0]),
                               moving, aim, item)

    def value(self, s, reward):
        effort = 1 - .5**(s.ticks/18.)
        participation = s.weighted/s.ticks if s.ticks else 0.
        return evaluate(self.m.drives[s.kind], reward, effort, min(1., participation),
                        min(1., s.cost/100.), self.policy)

    def close(self, s, outcome, reason, reward, proof=None):
        m = self.m
        kind = s.kind
        ref = m.source
        if proof:
            s.links['结果证据'] = proof
        previous = m.drive_sources.get(kind)
        if previous:
            s.links['上次欲望依据'] = previous
        # Exposure is bounded, based on submitted work time, not hit count.
        values = self.value(s, reward)
        index = len(self.episodes)
        s.evidence.update({'投入（刻）': s.ticks, '同期净损失（HP）': s.loss, '分摊损失（HP）': s.cost})
        if s.loss:
            s.gaps.add('按并行投入均分同期净失血，不能证明行动导致伤害')
        self.episodes.append(dict(kind=kind, target=s.target, outcome=outcome, reason=reason,
            start=s.start, end=ref, refs=[dict(src, label=label) for label, src in s.links.items()],
            evidence=s.evidence, gaps=sorted(s.gaps), **values))
        if values['before'] != values['after']:
            m.drives[kind] = values['after']
            m.drive_sources[kind] = dict(ref, episode=index)
        m.emit('欲望', s.target, f'{kind} · {outcome} · {reason}', kind=kind,
               before=values['before'], after=values['after'], episode=index, source=previous,
               rate=values['rate'])

    def hunt(self, target, start):
        if target not in self.hunts:
            self.hunts[target] = Segment(KILL, target, start)
        return self.hunts[target]

    def finish_hunt(self, target, why, proof=None, kill=None):
        s = self.hunts.pop(target)
        complete = kill is not None
        amount = None
        if complete:
            amount = kill.get('contribution')
            result = '亲手完成'
            if amount is None:
                s.gaps.add('击杀已确认，缺同生命有效贡献，暂停评价')
        elif why in ('本人阵亡', '目击目标阵亡'):
            result = '机会消失' if why == '目击目标阵亡' else '未完成'
            if s.damage:
                amount = s.damage
                s.gaps.add('只取连续目击段中的最大可证贡献，不跨失联相加')
            elif s.shots and not s.anonymous and (s.aligned or not self.conservative):
                amount = 0
                s.gaps.add('截至结束没有命中反馈，零仅指本段已观察进展')
            else:
                s.gaps.add('没有可核实的进展，不能按零伤害评价')
        else:
            result = '暂未结算' if why == '比赛结束' else '放下'
            s.gaps.add('没有确定结局，保留记录，不奖惩')
        if s.anonymous:
            s.gaps.add('期间有匿名或缺量命中，未分配给目标')
        reward = progress(amount, complete, linear=self.policy=='linear')
        if self.conservative and not complete and reward is not None:
            # Only use possible damage to veto a fragile direction of change.
            # It is never credited, never used to identify a shooter or victim.
            upper = progress(max(s.possible, amount), False)
            if s.rocket:
                s.gaps.add('有火箭实发，不能排除延迟命中，不对未完成追杀定性')
                reward = None
            elif upper > reward:
                low, high = self.value(s, reward)['score'], self.value(s, upper)['score']
                s.evidence.update({'下界评价':low, '宽松上界评价':high})
                if low <= 0 <= high:
                    s.gaps.add('不确定进展足以改变符号，暂缓评价')
                    reward = None
        if self.conservative and s.shots:
            if not s.aligned:
                s.gaps.add('实发缺少近期单一对象的攻击提交，不能按未命中处理')
            else:
                s.gaps.add('近期攻击与实发时段相符，未识别逐发目标')
        s.evidence.update({'亲手完成': '是' if complete else '否',
                           '个人有效贡献（HP）': amount if amount is not None else '未知',
                           '进展口径': '击杀回执' if complete else '可证下界',
                           '投入期间实发（次）': s.shots})
        self.close(s, result, why, reward, proof)

    def combat(self, obs, cmd, moved, dt, loss, events, hurt):
        now = self.m.source
        shots = [ref for e, ref in events if e['type']=='shot']
        visible = {f['id'] for f in obs['visible'] if f['kind']=='enemy'}
        if cmd:
            c = cmd.choice
            tracking = moved and c['tactic'] in ('接近', '追踪') and c['target']
            working = cmd.enemy if cmd.attack and cmd.enemy else tracking
            # Each lost HP can be charged at most once across concurrent pursuits.
            cmd.shares = max(1, 2*bool(working) + int(bool(moved and (
                cmd.item or '安全' in c['terms']))))
            if working:
                s = self.hunt(working, cmd.ref)
                s.work(cmd, dt, loss, hurt)
                if self.conservative and cmd.attack:
                    s.armed = True
                    s.links.setdefault('向该目标提交攻击', cmd.ref)
                    self.triggers[working] = cmd.ref
                s.shots += len(shots)
                if shots:
                    s.links.setdefault('同期实发', shots[0])
                    if self.conservative:
                        # Reject a possible tail from a previous target. Even a
                        # matching trigger is not a projectile-to-target ID.
                        recent = {k for k,r in self.triggers.items() if now['tic']-r['tic'] <= 12}
                        if recent == {working} and s.armed:
                            s.aligned = True
                            s.links.setdefault('相符的攻击提交', self.triggers[working])
                            s.links.setdefault('相符时段实发', shots[0])
                if not self.bout:
                    self.bout = Segment(CONTACT, None, cmd.ref)
                self.bout.work(cmd, dt, loss, hurt)
        if shots:
            if self.conservative and (obs['self']['weapon']==5 or cmd and cmd.me['weapon']==5):
                for s in self.hunts.values():
                    s.rocket = True
            if not self.bout:
                self.bout = Segment(CONTACT, None, shots[0])
            self.bout.links.setdefault('首次实发', shots[0])
            self.bout.shots += len(shots)
            self.bout.last = now['tic']
        if self.bout and hurt.get('event') is not None:
            self.bout.links.setdefault('期间受伤', hurt)
        for key, s in self.hunts.items():
            if key not in visible:
                s.chain = 0
        for e, ref in events:
            target = e.get('source')
            if e['type']=='hit':
                if not target or e.get('effective') is None:
                    for s in self.hunts.values():
                        s.anonymous = True
                        s.possible += e.get('amount', 100)
                    continue
                s = self.hunt(target, ref)
                s.possible += e['effective']
                s.chain += e['effective']
                if s.chain > s.damage:
                    s.damage = s.chain
                    s.links['具名进展'] = ref
            elif e['type']=='kill' and target:
                self.hunt(target, ref)
                self.finish_hunt(target, '击杀回执', ref, e)
            elif e['type']=='witnessed_death' and target in self.hunts:
                self.finish_hunt(target, '目击目标阵亡', ref)
        for target, s in list(self.hunts.items()):
            if s.ticks and now['tic']-s.last >= QUIET and (KILL,target) not in self.m.intents:
                # Keep damage in a single opportunity until a definitive
                # boundary. Never re-award progress for a switch or a pause.
                if not s.damage and not s.shots:
                    self.finish_hunt(target, '已无行动与意图支持')

    def finish_bout(self, reason, proof=None):
        s, self.bout = self.bout, None
        s.evidence['实际消耗弹药开火（次）'] = s.shots
        # Damage already contributes to cost. Don't pay again for being hurt.
        if s.shots:
            reward = 1-.5**(s.shots/2)
            s.gaps.add('以实发估计交锋，不推断互射对象或乐趣')
            self.close(s, '发生交锋', reason, reward, proof)
        else:
            s.gaps.add('没有实发证据，含追踪、空转或徒手的可能')
            self.close(s, '未确认交火', reason, None, proof)

    def supplies(self, obs, cmd, moved, dt, loss, hurt):
        me, now = obs['self'], self.m.source
        item = cmd.item if cmd else None
        if moved and item:
            if self.route and item['id'] != self.route.target:
                self.close(self.route, '放下', '改走另一条补给路线', None)
                self.route = None
            if not self.route:
                self.route = Segment(SURVIVE if item['kind']=='medkit' else IMPROVE,
                                     item['id'], cmd.ref)
                self.route.evidence.update({'补给类别':item['kind'], '武器槽':str(item.get('weapon',0))})
            self.route.work(cmd, dt, loss, hurt)
            if self.conservative and item['kind']=='medkit' and IMPROVE in cmd.support:
                self.route.links.setdefault('补给行动由变化支持', cmd.ref)
                self.route.gaps.add('医疗路线由变化意图支持，恢复记入求生，不转借参与加成')
        fleeing = cmd and moved and '安全' in cmd.choice['terms']
        if fleeing:
            if not self.escape:
                self.escape = Segment(SURVIVE, cmd.enemy, cmd.ref)
            if self.conservative:
                if cmd.enemy != self.escape.target:
                    self.escape.target = None
                self.escape.links.setdefault('撤离行动 · '+cmd.enemy, cmd.ref)
                self.escape.evidence['末次撤离对象'] = cmd.enemy
                self.escape.evidence.setdefault('首次撤离对象', cmd.enemy)
                if self.escape.target is None:
                    self.escape.gaps.add('这次撤离涉及多个对象，参与量按各次行动汇总')
            self.escape.work(cmd, dt, loss, hurt)
        if cmd and not me['dead']:
            hp = me['hp'] - cmd.me['hp']
            weapons, restored, pools, armor = gains(cmd.me, me)
            if hp > 0:
                self.gain(SURVIVE, cmd, min(1., hp/25.), {'生命净增（HP）': hp}, {'medkit'})
            if weapons or pools or armor:
                benefit = max(1. if weapons else 0., .6 if restored else 0.,
                              min(.3, sum(pools.values())/40.), min(.7, armor/100.))
                types = set()
                if weapons or pools:
                    types.update(('weapon', 'ammo'))
                if armor:
                    types.add('armor')
                self.gain(IMPROVE, cmd, benefit, {'新增可用武器槽': ','.join(weapons) or '无',
                    '恢复可用武器槽': ','.join(restored) or '无', '护甲净增': armor,
                    '弹药池净增': sum(pools.values())}, types, set(weapons) | set(pools))
        if self.route and (now['tic'] - self.route.last >= QUIET or self.route.target in obs.get('gone', ())):
            self.close(self.route, '放下', '线索消失或停止前进，未确认获得', None)
            self.route = None
        if self.escape:
            s = self.escape
            threatened = any(f['kind']=='enemy' for f in obs['visible']) or 'event' in hurt
            s.quiet = 0 if threatened else s.quiet + dt
            if not me['dead'] and s.quiet >= QUIET:
                s.gaps.add('只确认暂时脱离视野且无新增受伤，不保证安全')
                self.close(s, '暂时脱离', '连续一秒未见对手且未受伤', .8)
                self.escape = None
            elif now['tic'] - s.last >= QUIET and threatened and not me['dead']:
                self.close(s, '放下', '已停止撤离，无法判定结果', None)
                self.escape = None

    def gain(self, kind, cmd, reward, evidence, types, slots=None):
        route = self.route
        slot = route.evidence['武器槽'] if route else None
        matched = (route and route.evidence['补给类别'] in types
                   and (slot == '0' or slots and (slot in slots or slot == '4' and '2' in slots))
                   and self.m.source['tic']-route.last <= 6)
        if matched:
            s, self.route = route, None
        else:
            s = Segment(kind, None, cmd.ref)
        s.evidence.update(evidence)
        s.gaps.add('同生命净差推断，不能确认具体拾取物')
        self.close(s, '与投入相符' if matched else '仅确认所得', '自身状态净增', reward)

    def flush(self, why, proof=None):
        for target in list(self.hunts):
            self.finish_hunt(target, why, proof)
        if self.bout:
            self.finish_bout(why, proof)
        for s in (self.route, self.escape):
            if s:
                failed = why == '本人阵亡' and self.m.source['tic'] - s.last <= 6
                self.close(s, '受挫' if failed else '暂未结算', why, 0. if failed else None, proof)
        self.route = self.escape = None
        self.triggers.clear()

    def observe(self, obs):
        """Settle before processing fresh stimuli or generating the next candidates."""
        now, me = self.m.source, obs['self']
        cmd, self.pending = self.pending, None
        self.episodes = []
        if self.last_seen:
            if now['tic'] <= self.last_seen['tic']:
                raise ValueError('重复或逆序采样')
            if now['life'] != self.last_seen['life']:
                self.flush('重生断点')
                cmd = None
        self.last_seen = now
        events = [(e, dict(now, event=i, event_tic=e['tic'])) for i,e in enumerate(obs['events'])]
        dt = now['tic']-cmd.ref['tic'] if cmd else 0
        loss = max(0, cmd.me['hp']-me['hp']) if cmd else 0
        moved = cmd and cmd.moving and dist((cmd.me['x'],cmd.me['y']), (me['x'],me['y'])) >= 1.
        hurt = next((ref for e,ref in events if e['type']=='hurt'), now)
        death = next((ref for e,ref in events if e['type']=='death'), None)
        self.combat(obs, cmd, moved, dt, loss, events, hurt)
        self.supplies(obs, cmd, moved, dt, loss, hurt)
        if me['dead'] or death:
            self.flush('本人阵亡', death)
        elif obs.get('final'):
            self.flush('比赛结束')
        elif self.bout and now['tic']-self.bout.last >= QUIET:
            self.finish_bout('交锋中断一秒')
