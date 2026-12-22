"""Offline audit: from repository root run python -X utf8 -m docs.audit.check."""
from collections import Counter
from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
from pathlib import Path
from time import perf_counter
from PIL import Image
from mindtrace.archive import read_trace
from mindtrace.brain import Brain, Config
from mindtrace.arena import Arena
from mindtrace.body import Body
from tools.audit import check
from mindtrace.server import stream
import gzip


def error(a, b):
    if a == b:
        return 0
    if isinstance(a, dict) and isinstance(b, dict) and a.keys() == b.keys():
        return max(error(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return max(map(error, a, b))
    if type(a) is float and type(b) is float:
        return abs(a-b)
    return float('inf')


def audit(folder):
    m = json.loads((folder/'manifest.json').read_text('utf8'))
    result = dict(id=folder.name, map=m['map'], enhanced=m['enhanced'], seconds=m['seconds'],
                  tics_per_sec=m['tics_per_sec'], peak_rss=m['peak_rss'], anomalies=m['anomalies'])
    if not m['trace']:
        return result
    log = StringIO()
    try:
        with redirect_stdout(log):
            check(folder)
        result['alignment'] = log.getvalue().splitlines()[-1]
    except AssertionError:
        result['alignment'] = 'FAIL'
    result['trace_bytes'] = sum(f.stat().st_size for f in folder.glob('*.gz'))
    result['video_bytes'] = sum(f.stat().st_size for f in folder.glob('*.jpgs'))
    arena = Arena(m['map'])
    counts, examples = Counter(), {}
    cpu = 0
    for i, player in enumerate(m['players']):
        who = player['id']
        if not i:
            packet = stream(folder,who)
            result['P1_stream_bytes'] = [len(packet),len(gzip.decompress(packet))]
        rows = list(read_trace(folder/(who+'.gz')))
        brain = Brain(player['traits'], arena, m['seed']+71*i, config=Config(**m['config']))
        body = Body(arena)
        if m['video']:
            offsets = json.loads((folder/(who+'.idx')).read_text())
            data = (folder/(who+'.jpgs')).read_bytes()
            for start,end in zip(offsets,offsets[1:]):
                with Image.open(BytesIO(data[start:end])) as im:
                    im.load()
                    assert im.size == (m['width'],m['height'])
                    counts['decoded'] += 1
        for j, r in enumerate(rows):
            def note(key, detail=''):
                counts[key] += 1
                examples.setdefault(key,[who,r['tic'],detail])
            note('frames')
            obs = {k:r[k] for k in ('tic','self','visible','events','gone','feedback')}
            start = perf_counter()
            feedback = body.feedback(obs['self'])
            plan = brain.step(obs)
            action,report = body.execute(obs,plan,m['step'])
            cpu += perf_counter()-start
            b = r['brain']
            for field in ('goal','tactic','target','focus','fire'):
                if plan.get(field) != b.get(field):
                    note(field+'_diff')
            if any(v['kind']=='rocket' for v in r['visible']):
                note('rocket_visible')
            for key,new,old in [('feedback',feedback,r['feedback']),('brain',plan,b),
                                ('body',report,r['body']),('action',action,r['action'])]:
                new = json.loads(json.dumps(new))
                if new != old:
                    delta = error(new,old)
                    if delta > 1e-9:
                        note(key+'_material')
                    else:
                        result['max_small_delta'] = max(result.get('max_small_delta',0), delta)
                    note(key+'_diff', {k:[new[k],old.get(k)] for k in new if new[k]!=old.get(k)} if isinstance(new,dict) else [new,old])
            for key in r['gone']:
                note('gone',key)
                if any(v['id']==key for row in rows[j+1:j+7] if row['tic']<=r['tic']+6 for v in row['visible']):
                    note('visible_again_within_6',key)
            if b['fire'] and not r['action'][0]:
                note('fire_intent_without_command')
            if r['body'].get('dodge'):
                note('dodge')
            if b['options'] and len(b['options'])>1 and b['options'][0]['score']==b['options'][1]['score']:
                note('tie')
            if folder.name.endswith('97d4a6') and who=='P2' and r['tic']==175:
                result['tic175'] = dict(options=b['options'][:3],action=r['action'],body=r['body'],
                                        recalled=b['changes'],memory=b['memory'][3])
            if folder.name.endswith('97d4a6') and who in ('P1','P2') and r['tic']<=175:
                item = 'Medikit@-320,-236'
                changes = [s for s in b['changes'] if item in s]
                if changes or r['tic'] in (173,175):
                    result.setdefault('medikit',[]).append(dict(
                        who=who,tic=r['tic'],changes=changes,
                        slots=[n for n,v in enumerate(b['memory'],1) if v['id']==item],
                        attention=[v['id'] for v in b['attention'][:3]]))
            if folder.name.endswith('04a3be') and who=='P3' and r['tic'] in (349,351):
                result[str(r['tic'])] = [b['goal'],b['target'],b['tactic'],b['focus']]
    return dict(result, counts=counts,first=examples,brain_body_ms_per_frame=round(cpu*1000/counts['frames'],4))


if __name__ == '__main__':
    print(json.dumps([audit(f.parent) for f in sorted(Path('matches').glob('*/manifest.json'))],
                     ensure_ascii=False,indent=2))
