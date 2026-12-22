"""A career can carry people, never map positions or a listing of seats."""
from copy import deepcopy

from .memory import Slot
from .motives import Intent, KINDS, KILL, CONTACT

COUNTERS = ('count', 'taken', 'dealt', 'losses', 'wins', 'origin', 'exchange_ref')


def export_mind(memory, motives, identities):
    def identity(key):
        return key[1:] if key.startswith('@') else identities.get(key, key)

    people = {}
    for level, slots in enumerate((memory.recent, memory.learned), 1):
        for i, s in enumerate(slots, 1):
            if s.kind == 'enemy':
                key = identity(s.id)
                row = people.setdefault(key, dict(uid=key, **{k:getattr(s,k) for k in COUNTERS}))
                row[f'level{level}'] = i
    # Local plans and immediate danger terminate at the map boundary.
    intents = [dict(i.export(), target=identity(i.target)) for i in motives.intents.values()
               if i.target and i.kind in (KILL, CONTACT) and identity(i.target) in people]
    metadata = {} if motives.model == 'v2' else dict(model=motives.model)
    return deepcopy(dict(version=1, **metadata, source=motives.source, drives=motives.drives,
                         drive_sources=motives.drive_sources, people=list(people.values()), intents=intents))


def restore_mind(memory, motives, snapshot):
    data = deepcopy(snapshot)
    if data.get('model', 'v2') != motives.model:
        raise ValueError('生涯模型不匹配')
    if data['version'] != 1 or set(data['drives']) != set(KINDS):
        raise ValueError('心智快照格式不兼容')
    motives.match_origin = data['source']
    motives.drives = data['drives']
    motives.drive_sources = data.get('drive_sources', {})
    people = {row['uid']:Slot('@'+row['uid'], 'enemy', '过去的对手', None,
                              **{k:row[k] for k in COUNTERS}) for row in data['people']}
    for level, queue in enumerate((memory.recent, memory.learned), 1):
        pos = f'level{level}'
        rows = sorted((p for p in data['people'] if pos in p), key=lambda r:r[pos])
        queue.extend(people[p['uid']] for p in rows)
    for i in data['intents']:
        key = i['target'] = '@'+i['target']
        i.setdefault('drive_source', i['last'])
        motives.intents[i['kind'],key] = Intent(**i)


def recognize(memory, motives, identities, obs):
    """Bind dormant identities only when this observer gets licensed evidence."""
    known = [e['source'] for e in obs['events'] if e.get('source')]
    known += [f['id'] for f in obs['visible'] if f['kind']=='enemy']
    for key in dict.fromkeys(known):
        old = '@'+identities.get(key, key)
        slot = memory.history(old)
        if not slot:
            continue
        slot.id, slot.name = key, '选手 '+key
        for kind in (KILL, CONTACT):
            intent = motives.intents.pop((kind,old), None)
            if intent:
                intent.target = key
                motives.intents[kind,key] = intent
        motives.emit('记忆', key, f'认出旧对手 [{key}] · 危险 {slot.danger:.2f}',
                     source=slot.exchange_ref or slot.origin)
