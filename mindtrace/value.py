"""Map outcome values to a bounded preference adjustment per opportunity."""
from math import log1p
from .motives import CONTACT, KILL, IMPROVE, SURVIVE


def weigh(motives, terms, focus, enemy, fire, detail, *, precise=False, log_value=False):
    # A base payoff can be increased by at most a quarter.
    # Decompose direct combat into two disjoint shares. Never sum all targets.
    groups = []
    if '交火' in terms:
        groups.extend([(KILL, focus, .5*terms['交火'] + terms['伤势']),
                       (CONTACT, focus, .5*terms['交火'])])
    elif '安全' in terms:
        groups.append((SURVIVE, focus, terms['安全']))
    elif '补给' in terms:
        groups.append((IMPROVE, focus, terms['补给']))
    elif '探索' in terms:
        groups.append((CONTACT, None, terms['探索']))
    elif '先手' in terms:
        groups.append((KILL, focus, terms['先手']))
    elif '线索' in terms and '耗时' in terms:
        groups.extend([(KILL, focus, .5*terms['线索']), (CONTACT, focus, .5*terms['线索'])])
    elif '线索' in terms:
        groups.append((CONTACT, focus, terms['线索']))

    # Firing during a retreat/supply run is compatible, with a smaller
    # opportunity than aiming in place. The command can still fail in Body.
    if fire and enemy and '交火' not in terms:
        groups.append((KILL, enemy, 8.))
    result = [] if detail else None
    for kind, key, benefit in groups:
        intent = motives.intents.get((kind, key)) or motives.intents.get((kind, None))
        if intent:
            weight = log1p(9*intent.strength)/log1p(9) if log_value else intent.strength
            points = .25*benefit*weight
            if not precise:
                points = round(points, 1)
            terms['意图·'+kind] = points
            if detail:
                result.append(dict(kind=kind, target=intent.target,
                                   strength=intent.strength, benefit=benefit, points=points))
    return result


def sources(brain, focus, target, support, terms, *, via=None):
    """Locators only for facts actually used. Never search observer frames."""
    refs = []
    def add(label, key, origin):
        if origin:
            ref = dict(origin, label=label, id=key)
            if ref not in refs:
                refs.append(ref)

    memory = brain.memory
    add('自身状态与性格', None, memory.source)
    for key in dict.fromkeys((focus, target, via)):
        if not key:
            continue
        a = brain.pick.get(key)
        slot = memory.history(key)
        if a:
            add('注意排序', key, memory.source)
            if a['source'] != '记忆':
                add(a['source'], key, memory.source)
        if slot:
            add('记忆形成', key, slot.origin)
            if a and a['source'] == '记忆':
                add('记忆中的线索', key, slot.sight)
            if slot.kind == 'enemy':
                add('危险评价更新', key, slot.exchange_ref)

    if '切换' in terms or target != focus and target is not None:
        add('上次决定', None, brain.last_choice)
    if '补给' in terms and brain.enemy:
        add('移动时瞄准的对手', brain.enemy, memory.source)
    if any(k in terms for k in ('风险', '交火中断', '安全', '暴露')):
        for key, (f, a, _) in brain.entries.items():
            if f['kind'] == 'hurt' or (f['kind'] == 'enemy' and a['source'] != '记忆'):
                slot = memory.get(key)
                src = slot.sight if slot and a['source'] == '记忆' else memory.source
                add('压力线索', key, src)
    for part in support:
        kind, key = part['kind'], part['target']
        intent = brain.motives.intents[kind,key]
        add(kind+'欲望依据', key, intent.drive_source)
        add(kind+'意图形成', key, intent.origin)
        if intent.last != intent.origin:
            add(kind+'意图强化', key, intent.last)
    return refs
