"""Pure decision kernel. Input is a participant's evidence, never global truth."""
from dataclasses import dataclass
from math import atan2, cos, degrees, dist, exp, isfinite, radians, sin
from random import Random

from .memory import Memory
from .growth import POLICY
from .pursuit import Pursuits
from .motives import Motives
from .mind_transfer import export_mind, recognize, restore_mind
from .value import sources, weigh

FIGHT, SEEK, FLEE, RESTOCK = '消灭敌人', '寻找交战机会', '脱离危险', '改善自身状态'
ITEMS = {'medkit', 'armor', 'weapon', 'ammo'}
NAMES = 'persistence courage vigilance spacing patience'.split()


@dataclass(frozen=True)
class Config:
    slots: int = 12
    depth: int = 24
    promotion: int = 3
    attention: tuple = (35, 30, 15, 10, 10)
    # Experimental effect kept independent of the persistence gene by default.
    concentrate: bool = False
    retarget: float = 2.5
    encounter_gap: int = 18
    speed: float = 200.
    # Older archives used the raw floating point distances when choosing cover.
    stable_routes: bool = False
    # Defaults reproduce archives written before these fields existed.
    precise_scores: bool = False
    absence_samples: int = 1
    en_route: bool = False
    supply_revision: int = 0  # absent in archives with selected-weapon valuation
    life_baseline: bool = False  # absent in recordings comparing across respawns
    model: str = 'v2'
    growth: str = POLICY
    log_value: bool = False


def xy(f):
    return f['x'], f['y']


def project(p, yaw, d):
    a = radians(yaw)
    return p[0] + d*cos(a), p[1] + d*sin(a)


def angle(a, b):
    return degrees(atan2(b[1]-a[1], b[0]-a[0]))


def delta(a, b):
    return abs((a - b + 180) % 360 - 180)


class Brain:
    def __init__(self, traits, arena, seed, *, config=None, v2=False, trace=False,
                 match='', identities=None, snapshot=None, model='v2', growth=POLICY):
        c = self.cfg = config or Config(stable_routes=v2, precise_scores=v2,
                                        absence_samples=3 if v2 else 1, en_route=v2,
                                        supply_revision=1 if v2 else 0, life_baseline=v2,
                                        model=model, growth=growth)
        self.t = {k: float(traits[k]) for k in NAMES}
        if not all(0 <= x <= 1 for x in self.t.values()):
            raise ValueError('性格参数超出 [0,1]')
        self.arena, self.rng = arena, Random(seed)
        self.memory = Memory(c.slots, c.depth, c.promotion)
        self.motives = Motives(self.t['persistence'], shortage_changes=c.supply_revision >= 1,
                               model=c.model) if v2 else None
        self.learning = Pursuits(self.motives, c.growth) if v2 and c.model != 'v2' else None
        self.detail = trace and v2
        self.match = match
        self.identities = dict(identities or {})
        self.last_choice = None
        if self.detail:
            self.memory.record = self.motives.emit
        if snapshot:
            if not v2:
                raise ValueError('旧版决策不接受生涯快照')
            restore_mind(self.memory, self.motives, snapshot)
        self.ideal = 80 + 320*self.t['spacing']
        self.goal, self.target, self.tactic, self.focus = SEEK, None, '', None
        self.waypoint = None
        self.checked = {}
        self.life = None
        self.had_focus = set()
        self.finished = set()
        self.last_visible = {}
        self.check_started = None

    def snapshot(self):
        if not self.motives or not self.memory.source:
            raise ValueError('尚无第二版决策可存档')
        return export_mind(self.memory, self.motives, self.identities)

    def commit(self, action, report):
        """Call only for submitted commands. A final plan is never evidence of effort."""
        if self.learning and self.options:
            self.learning.commit(self.me, self.options[0], self.enemy, self.entries, action, report)

    def _need(self, f):
        me = self.me
        kind = f['kind']
        if kind == 'medkit':
            return min(1., max(0., (100-me['hp'])/60))
        if kind == 'armor':
            return max(0., 1 - me['armor']/100)
        if self.cfg.supply_revision >= 1:
            # The observation exposes reserves only for owned weapons.
            # A missing compatible weapon gives no immediate ammo utility.
            slot = str(f.get('weapon'))
            weapons = me['weapons']
            if kind == 'weapon' and slot not in weapons:
                return 1.
            pool = ('2','4') if slot in ('2','4') else (slot,)
            reserve = max((weapons.get(w, -1) for w in pool), default=-1)
            if reserve < 0:
                return 0.
            shortage = max(0., 1 - reserve/22)
            return shortage if kind == 'ammo' else .08 * shortage
        if kind == 'ammo':
            return max(0., 1 - me['ammo']/22)
        return .08 if str(f.get('weapon')) in me['weapons'] else 1.

    def _events(self, events):
        """One pulse per direction and rough site. Never infer a shooter from pain."""
        out = {}
        for index, e in enumerate(events):
            self.memory.event = index
            kind = e['type']
            if kind in ('hurt', 'hit', 'death', 'kill') and e.get('source') != self.me['id']:
                self.memory.exchange(e, self.now)
            if kind == 'kill' and e.get('source'):
                self.finished.add(e['source'])
            if kind not in ('sound', 'hurt', 'death'):
                continue
            yaw = e.get('yaw')
            sector = '-' if yaw is None else str(round(yaw/45)%8)
            key = f'{kind}:{round(self.p[0]/192)}:{round(self.p[1]/192)}:{sector}'
            name = e.get('name') or {'sound':'动静', 'hurt':'受伤', 'death':'阵亡'}[kind]
            amount = (e.get('amount') or 0) + out.get(key, {}).get('amount', 0)
            out[key] = dict(id=key, kind=kind, name=name, yaw=yaw, amount=amount,
                            strength=e.get('strength'), x=self.p[0], y=self.p[1])
        self.memory.event = None
        return out

    def _rank(self, fact, source, confidence):
        k, key = fact['kind'], fact['id']
        history = self.memory.history(key)
        distance = dist(self.p, xy(fact))
        near = 1/(1+distance/240)
        alert = self.t['vigilance']
        if k == 'enemy':
            danger = history.danger if history else .5
            priority = 50 + 16*near + 12*danger
            if source == '眼前' and self.now - self.last_visible.get(key, -999) >= self.cfg.encounter_gap:
                priority += 30*alert
            note = f'对手 · 距离 {distance:.0f}，危险 {danger:.2f}'
        elif k in ITEMS:
            need = self._need(fact)
            priority = 4 + 16*near + need*{'medkit':83, 'armor':38, 'weapon':34, 'ammo':52}[k]
            note = f'需求 {need:.0%}，距离 {distance:.0f}'
        elif k == 'rocket':
            priority, note = 90 + near*40, '可见弹丸'
        elif k == 'hurt':
            priority = 54 + 45*alert + min(50, fact['amount'])
            note = f"受伤 {fact['amount']}，警觉 {alert:.0%}"
        elif k == 'death':
            priority, note = 140, '阵亡位置'
        else:
            priority = 12 + 45*alert + {'近':20, '中':10}.get(fact.get('strength'), 0)
            note = f"声音 {fact.get('strength') or '未知距离'}，警觉 {alert:.0%}"
        if key == self.target:
            priority += 12
            note += '，原目标'
        if source == '记忆':
            note += f'，时效 {confidence:.0%}'
        return dict(id=key, kind=k, name=fact['name'], priority=round(priority*confidence, 1),
                    source=source, why=note)

    def _attend(self, current):
        m, cfg = self.memory, self.cfg
        ranked = []
        for f in current.values():
            source = {'hurt':'痛觉', 'sound':'听觉', 'death':'自身'}.get(f['kind'], '眼前')
            ranked.append(self._rank(f, source, 1.))
        for s in m.recent:
            if not s.fact or s.id in current or s.id in self.finished or s.kind == 'death':
                continue
            if s.confidence(self.now) > .12:
                ranked.append(self._rank(s.fact, '记忆', s.confidence(self.now)))
        ranked.sort(key=lambda row: -row['priority'])
        weights = cfg.attention
        if cfg.concentrate and len(weights) == 5:
            weights = tuple(round(a + (b-a)*self.t['persistence'], 1)
                            for a, b in zip(weights, (60, 15, 10, 8, 7)))
        for i, row in enumerate(ranked):
            row.update(rank=i+1, weight=weights[i] if i < len(weights) else 0)
            if not row['weight']:
                row['why'] += '，未入选'
        # Weak observations enter first so higher ranks retain priority even
        # when multiple items arrive together in a nearly empty queue.
        for row in reversed(ranked):
            key, k = row['id'], row['kind']
            if key not in current or k == 'rocket':
                continue
            if not row['weight'] and k not in ('death', 'hurt'):
                continue
            old = m.get(key)
            last = self.last_visible.get(key, -999) if k in ITEMS or k == 'enemy' else (
                old.seen if old else -999)
            independent = self.now - last >= cfg.encounter_gap
            if self.motives and independent:
                self.encounters.add(key)
            pos = 1 if k in ('hurt', 'death') else 1 + round(
                (cfg.slots-1) * (1-row['weight']/weights[0]))
            m.observe(current[key], self.now, pos, independent)
        return ranked

    def _option(self, goal, tactic, target, focus, why, terms, dest=None, look=None, fire=False):
        if not self.motives and self.goal == FIGHT and self.target in self.valid_targets and target != self.target:
            terms['放弃'] = -14*self.t['persistence']
        if self.tactic and (self.goal, self.tactic, self.focus) != (goal, tactic, focus):
            terms['切换'] = -self.cfg.retarget
        if self.motives:
            # Persistence already controls the half-life. Do not levy an
            # extra persistence tax on abandoning or avenging a defeat.
            terms.pop('旧败', None)
            support = weigh(self.motives, terms, focus, self.enemy, fire, self.detail or self.learning,
                            precise=self.cfg.precise_scores, log_value=self.cfg.log_value)
        if self.cfg.precise_scores:
            score = sum(terms.values())
        else:
            terms = {k: round(v, 1) for k, v in terms.items()}
            score = round(sum(terms.values()), 1)
        self.options.append(dict(goal=goal, tactic=tactic, target=target, focus=focus,
                                 why=why, terms=terms, score=score,
                                 destination=list(dest) if dest else None,
                                 look=list(look) if look else None, fire=bool(fire)))
        if self.learning:
            self.options[-1]['support'] = support
        if self.detail:
            self.options[-1].update(order=len(self.options)-1, support=support,
                                    refs=sources(self, focus, target, support, terms))

    def _search(self):
        if (self.waypoint is None or dist(self.p, self.waypoint) < 55
                or self.now > self.waypoint_expiry):
            self.waypoint = None
            pts = self.arena.points
            choices = self.rng.sample(pts, min(6,len(pts)))
            for q in sorted(choices, key=lambda q: abs(dist(q,self.p)-440)):
                if dist(q, self.p) >= 55 and isfinite(self.arena.distance(self.p, q)):
                    self.waypoint = q
                    break
            self.waypoint_expiry = self.now + 115
        self._option(SEEK, '接近', None, None, '寻找新的交战线索',
                     {'探索':8., '暴露':-10*self.pressure}, self.waypoint)

    def _trace_or_wait(self, f, a, confidence):
        key, last = f['id'], xy(f)
        route = self.arena.distance(self.p, last)
        if not isfinite(route):
            self.rejected.append(f'[{key}] 旧位置不可达')
            return
        if route < 42:
            self.finished.add(key)
            self.rejected.append(f'[{key}] 已到最后位置，没有新线索')
            return
        note = f'[{key}] 旧线索 {confidence:.0%}'
        self._option(FIGHT, '追踪', key, key, note+f'，路程 {route:.0f}',
                     {'线索':34*confidence, '注意':a['weight']*.14,
                      '耗时':-min(32, route/self.cfg.speed*6), '风险':-13*self.pressure*self.vulnerability},
                     last, last if self.arena.visible(self.p, last) else None)
        # The last visible point is a candidate sight line, not the true
        # current location of the target. Evaluate a few reachable stances.
        pts = [self.p] + sorted((q for q in self.arena.points if 48 <= dist(q,self.p) <= 155),
                                key=lambda q: abs(dist(q,last)-self.ideal))[:3]
        best = None
        for q in pts:
            if not self.arena.visible(q, last) or dist(q, last) < 55:
                continue
            if q != self.p and not self.arena.clear(self.p, q):
                continue
            cover = sum(not self.arena.clear(q, project(q,h,64)) for h in (0,90,180,270))/4
            fit = max(0., 1-abs(dist(q,last)-self.ideal)/230)
            travel = dist(q, self.p)/self.cfg.speed
            terms = {'先手':confidence*(20+14*fit+9*cover), '注意':a['weight']*.14,
                     '交火中断':-10*self.pressure*self.vulnerability,'等待':-15*(1-self.t['patience']),
                     '到达':-10*travel, '暴露':-(1-cover)*5*self.risk}
            if not best or sum(terms.values()) > best[0]:
                best = sum(terms.values()), q, terms, cover
        if best:
            _, q, terms, cover = best
            self._option(FIGHT, '等待', key, key,
                         note+f'，预瞄距离 {dist(q,last):.0f}，掩体 {cover:.0%}', terms,
                         q if dist(self.p,q)>32 else None, last)
        else:
            self.rejected.append(f'[{key}] 附近未找到能通视旧位置的架枪点')

    def _combat(self, f, a):
        key, point = f['id'], xy(f)
        d = dist(self.p, point)
        s = self.memory.history(key)
        danger = s.danger if s else .5
        failures = max(0, s.losses - s.wins) if s else 0
        injury = {'轻伤':4, '明显受伤':9, '重伤':19}.get(f.get('injury'), 0)
        facing = f.get('yaw')
        threat = .8 if facing is None else (.55 + .45*(1-delta(facing,angle(point,self.p))/180))
        exposure = self.vulnerability * (9 + 15*danger) * threat * (1 + self.pressure*.4)
        if self.me['weapon'] == 1:
            reward = 4 if d>72 else 28
        else:
            reward = 27 + 9/(1+d/240)
        unmet = 14*(1-exp(-.6*failures))*self.t['persistence']
        offset = d-self.ideal
        fit = min(1, abs(offset)/160)
        terms = {'交火':reward, '伤势':injury, '注意':a['weight']*.24, '旧败':unmet,
                 '风险':-exposure, '距离':-fit*5}
        note = f'[{key}] 距离 {d:.0f} / 偏好 {self.ideal:.0f}，危险 {danger:.2f}'
        self._option(FIGHT, '攻击', key,key,note,terms.copy(),None,point,True)
        if d > 55:
            movement = 15*max(-1,min(1,offset/155)) + (25 if self.me['weapon']==1 else 0)
            self._option(FIGHT,'接近',key,key,note,
                         {**terms,'缩距':movement,'进逼':-exposure*.14},point,point,True)
        back = project(self.p, angle(self.p,point)+180, 88)
        if self.arena.clear(self.p, back):
            self._option(FIGHT,'远离',key,key,note,
                         {**terms,'拉开':12*max(-1,min(1,-offset/120))-3},back,point,True)
        else:
            self.rejected.append(f'[{key}] 后方受阻')
        if key != self.target and self.target in self.valid_targets and self.goal == FIGHT:
            error = delta(angle(self.p,point), self.me['yaw'])
            if self.tactic == '检查' and key == self.focus and (
                    error <= 12 or self.now - self.check_started >= 24):
                self.checked[key] = self.now
            elif self.now-self.checked.get(key,-999)>42 and error > 12:
                heard = self.tactic == '检查' and key == self.focus
                self._option(FIGHT,'检查',self.target,key,
                             f'检查 [{key}]，保留 [{self.target}]',
                             {'新威胁':a['priority']*.39, '转向':-error/24,
                              '完成检查':5 if heard else 0,
                              '暴露':-12*self.pressure*self.vulnerability},
                             None,point)

    def _supply(self, f, a, confidence):
        key, k = f['id'], f['kind']
        need = self._need(f)
        if need <= 0:
            self.rejected.append(f'[{key}] 暂无补给需求')
            return
        route = self.arena.distance(self.p, xy(f))
        if not isfinite(route):
            self.rejected.append(f'[{key}] 补给不可达')
            return
        travel = route/self.cfg.speed
        if k == 'medkit':
            heal = 10 if '小' in f['name'] or '针' in f['name'] else 25
            gain = min(heal, 100-self.me['hp'])*(1+need)
        else:
            gain = need*{'ammo':32,'armor':20,'weapon':27}[k]
        self._option(RESTOCK,'拾取',key,key,
                     f"[{key}] {f['name']} · 可信 {confidence:.0%}，路程 {route:.0f}",
                     {'补给':gain*confidence, '注意':a['weight']*.12,
                      '耗时':-6*travel,'暴露':-self.risk*self.pressure*min(travel,1)*18},
                     xy(f),self.threat or xy(f),bool(self.threat))

    def _en_route(self):
        """Pair existing opportunities only. The next observation replans both legs."""
        supplies = [o for o in self.options if o['goal'] == RESTOCK]
        if not supplies:
            return
        pursuits = [o for o in self.options if o['goal'] == FIGHT
                    and o['tactic'] in ('接近', '追踪')]
        for base in pursuits:
            end = base['destination']
            direct = self.arena.distance(self.p, end)
            if not isfinite(direct):
                continue
            for item in supplies:
                via, key = item['destination'], item['target']
                first = self.arena.distance(self.p, via)
                if first <= 16 or first >= direct:
                    continue
                remaining = self.arena.distance(via, end)
                extra = max(0., first + remaining - direct)
                # Require forward progress and at most half a second of detour.
                delay = extra / self.cfg.speed
                if remaining >= direct or delay > .5:
                    continue
                # A side opportunity only earns its need/confidence-adjusted gain.
                # Discount by the fraction of the first leg spent off course.
                share = 1 - extra / first
                terms = {**base['terms'], '顺路补给': item['terms']['补给'] * share,
                         '绕行耗时': -6 * delay,
                         '额外暴露': -18 * self.risk * self.pressure * delay,
                         '追击延误': -delay * base['terms'].get('交火', base['terms'].get('线索', 0))}
                choice = dict(base, via=key, destination=via, terms=terms,
                              score=sum(terms.values()),
                              why=f"{base['why']} · 途经 [{key}]，直达 {direct:.0f}，"
                                  f"经由 {first:.0f} + {remaining:.0f}，多用 {delay:.2f} 秒，"
                                  f"补给 {item['terms']['补给']:.2f} × {share:.0%}")
                if self.detail:
                    choice.update(order=len(self.options), refs=sources(
                        self, base['focus'], base['target'], base['support'], terms, via=key))
                self.options.append(choice)

    def _inspect(self, f,a, confidence):
        yaw, key = f.get('yaw'), f['id']
        if yaw is None or key in self.finished:
            return
        if delta(yaw,self.me['yaw']) < 21:
            self.checked[key] = self.now
            self.finished.add(key)
            return
        if self.now - self.checked.get(key,-999) < 28:
            return
        keep = self.target in self.valid_targets
        self._option(FIGHT if keep else SEEK, '检查', self.target if keep else None, key,
                     f"[{key}] {f['name']} · 朝向 {yaw:.0f}°，尚未确认",
                     {'线索':a['priority']*.45,'转向':-3},None,project(self.p,yaw,240))

    def _evade(self):
        if not self.threat:
            return
        p, t = self.p, self.threat
        yaw = angle(p,t)
        pts = [project(p, yaw + a, 116) for a in (180,135,225,90,270)]
        choices = [(dist(q,t)-dist(p,t)+(150 if not self.arena.visible(t,q) else 0),q)
                   for q in pts if self.arena.clear(p,q)]
        if choices:
            # Symmetric directions can differ by an ulp between platform libms.
            # Keep first feasible direction at equal sub-microunit precision.
            if self.cfg.stable_routes:
                best, q = max(choices, key=lambda pair: round(pair[0], 9))
            else:
                best, q = max(choices)
            self._option(FLEE,'远离',None,self.enemy,
                         f'避开 [{self.enemy}] · 当前生命 {self.me["hp"]}',
                         {'安全':(7+18*(1-min(1,self.me['hp']/100)))*self.risk*self.pressure,
                          '掩护':best/30,'脱离':-5},q,t,True)
        elif self.detail:
            self.rejected.append(f'[{self.enemy}] 试探的撤离方向全部受阻')

    def step(self, obs):
        self.now, self.me = obs['tic'], obs['self']
        self.p = xy(self.me)
        self.memory.changes = []
        self.options, self.rejected = [], []
        if self.motives:
            self.encounters = set()
            self.memory.source = dict(match=self.match, player=self.me['id'],
                                      tic=self.now, life=self.me['life'])
            self.motives.start(self.memory.source, self.detail)
            if self.learning:
                self.learning.observe(obs)
            recognize(self.memory, self.motives, self.identities, obs)
        if self.me['life'] != self.life:
            self.goal,self.target,self.tactic,self.focus = SEEK,None,'',None
            self.life, self.waypoint = self.me['life'],None
            self.checked.clear()
            self.had_focus.clear()
            self.last_visible.clear()
            self.check_started = None
        for key in obs.get('gone',[]):
            self.memory.invalidate(key, '判断原位已空' if self.motives else '已确认物品不在原位')
        current = {f['id']:f for f in obs['visible']}
        current.update(self._events(obs['events']))
        self.finished.difference_update(current)
        ranked = self._attend(current)
        self.last_visible.update((f['id'],self.now) for f in obs['visible'] if f['kind']!='rocket')
        self.last_visible = {k:v for k,v in self.last_visible.items()
                             if self.now-v < self.cfg.encounter_gap}
        self.pick = {a['id']:a for a in ranked if a['weight'] > 0}
        entries = {}
        for key,a in self.pick.items():
            s = self.memory.get(key)
            if key in current:
                entries[key] = current[key], a, 1.
            elif s and s.fact:
                entries[key] = s.fact, a, s.confidence(self.now)
        self.valid_targets = {k for k,(f,_,_) in entries.items() if f['kind']=='enemy'}
        enemies = [f for k,(f,_,_) in entries.items() if k in current and f['kind']=='enemy']
        self.enemy = enemies[0]['id'] if enemies else None
        self.threat = xy(enemies[0]) if enemies else None
        self.risk = 1.45-.95*self.t['courage']
        effective = self.me['hp'] + .45*self.me['armor']
        self.vulnerability = self.risk*(1 + 1.4*(1-min(1.,effective/100)))
        self.pressure = min(2.,len(enemies)+sum(.3*c for f,_,c in entries.values() if f['kind']=='hurt'))
        if self.motives:
            self.entries = entries
            needs = {k:self._need(f) for k,(f,_,_) in entries.items() if f['kind'] in ITEMS}
            self.motives.update(obs, self.memory, entries, self.encounters, needs,
                                life_baseline=self.cfg.life_baseline)
            if self.detail:
                # One frame-level basis for common score components, rather
                # than a new copy of the same inputs for each alternative.
                self.basis = dict(risk=self.risk, vulnerability=self.vulnerability,
                                       pressure=self.pressure, ideal=self.ideal, needs=needs)
        if not self.me['dead']:
            self._search()
            for f, a, c in entries.values():
                if f['kind'] == 'enemy':
                    if a['source'] == '记忆':
                        self._trace_or_wait(f, a, c)
                    else:
                        self._combat(f, a)
                elif f['kind'] in ITEMS:
                    self._supply(f, a, c)
                elif f['kind'] in ('hurt','sound'):
                    self._inspect(f, a, c)
            self._evade()
            if self.cfg.en_route and self.motives:
                self._en_route()

        self.options.sort(key=lambda o: -o['score'])
        top = self.options[0] if self.options else dict(goal='重生中', tactic='重生中', target=None,
                 focus=None, destination=None, look=None, fire=False, why='阵亡，保留局内经验')
        # Retain the timestamp while the common motor turns through several observations.
        if top['tactic'] != '检查':
            self.check_started = None
        elif self.tactic != '检查' or self.focus != top['focus'] or self.check_started is None:
            self.check_started = self.now
        self.goal,self.target,self.tactic,self.focus = (top[k] for k in ('goal','target','tactic','focus'))
        if self.detail:
            self.last_choice = self.memory.source
            if self.options:
                tie = len(self.options) > 1 and top['score'] == self.options[1]['score']
                reason = '并列时按生成顺序' if tie else '得分最高'
                self.motives.emit('选择', self.focus, f"{self.tactic} · {reason}",
                                  option=top['order'], tie=tie)
        used = [self.focus]
        if self.cfg.supply_revision >= 1 and 'via' in top:
            used.append(top['via'])
        for key in used:
            if key not in current and key not in self.had_focus:
                self.memory.recall(key, self.now)
        self.had_focus = set(used)
        result = {k:top[k] for k in ('goal','target','tactic','focus','destination','look','fire')}
        if 'via' in top:
            result['via'] = top['via']
        if self.motives and not self.detail:
            return dict(**result, reason=top['why'])
        if self.detail:
            result['basis'] = self.basis
            if self.learning:
                result['episodes'] = self.learning.episodes
        if not self.motives:
            for o in self.options:
                for k in ('destination','look','fire'):
                    del o[k]
        return dict(**result, **(self.motives.summary() if self.motives else {}),
                    reason=top['why'], attention=ranked, changes=self.memory.changes,
                    options=self.options, rejected=self.rejected,
                    memory=[s.summary(self.now) for s in self.memory.recent],
                    experience=[s.summary(self.now,True) for s in self.memory.learned])

