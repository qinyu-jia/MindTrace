"""Build the offline MAP04 exhibit from the archived P1 view and decision log."""
from base64 import b64encode
import json
from pathlib import Path

from mindtrace.replay import frames, load, offsets
from mindtrace.settings import HOME


def export():
    folder = HOME / '20261220-232013-369a03'
    manifest = load(folder / 'manifest.json')
    assert manifest['map'] == 'map04' and manifest['step'] == 2
    names = {p['id']: p['name'] for p in manifest['players']}
    index = offsets(folder, 'P1')
    clip = []
    with (folder / 'P1.jpgs').open('rb') as video:
        for i, frame in enumerate(frames(folder, 'P1')):
            tic = frame['tic']
            if tic < 575:
                continue
            if tic > 975:
                break
            video.seek(index[i])
            jpeg = video.read(index[i+1] - index[i])
            brain = frame['brain']
            labels = {a['id']: a['name'] for a in brain['attention']}
            labels.update(names)
            options = []
            for option in brain['options'][:3]:
                target = labels.get(option['focus'], '')
                name = option['tactic'] + target
                if 'via' in option:
                    name += ' · 途经' + labels[option['via']]
                options.append([name, option['score']])
            clip.append(dict(t=tic, hp=frame['self']['hp'], options=options,
                             trigger=frame['body']['trigger']['reason'],
                             changes=brain['changes'], absence=frame['absence'],
                             terms=brain['options'][0]['terms'],
                             jpg=b64encode(jpeg).decode('ascii')))
    assert [f['t'] for f in clip] == list(range(575, 976, 2))
    path = Path(__file__).resolve().parents[1] / 'neoevo' / 'logic-clip.js'
    path.write_text('const hubClip = ' + json.dumps(clip, ensure_ascii=False,
                    separators=(',', ':')) + ';\n', encoding='utf8')


if __name__ == '__main__':
    export()
