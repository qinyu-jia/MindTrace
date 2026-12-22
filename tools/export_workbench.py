"""Package the native workbench modules and a read-only MAP04 archive."""
import json
import re
from base64 import b64encode
from pathlib import Path

from mindtrace.replay import catalog_entry, offsets, stream, load
from mindtrace.settings import HOME

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'neoevo' / 'hub-desk'
WEB = ROOT / 'web'
MATCH = HOME / '20261220-232013-369a03'
CHUNK = 35


def encode(data):
    return b64encode(data).decode('ascii')


def export_data():
    OUT.mkdir(exist_ok=True)
    entry = catalog_entry(MATCH)
    for player in entry['players']:
        seat = player['id']
        index = offsets(MATCH, seat)
        video = (MATCH / (seat + '.jpgs')).read_bytes()
        assert len(index) == entry['frames'] + 1 and index[-1] == len(video)
        def save(key, data):
            (OUT / (key+'.js')).write_text('window.hubData["'+key+'"]=' +
                json.dumps(data, separators=(',', ':')) + ';\n', encoding='ascii')
        save(seat, encode(stream(MATCH, seat)))
        for i in range(0, entry['frames'], CHUNK):
            save(f'{seat}-{i//CHUNK}', [encode(video[index[j]:index[j+1]])
                 for j in range(i, min(i+CHUNK,entry['frames']))])


def export_ui(match=MATCH, out=OUT):
    # A shared import map keeps module identity and supports file:// without a server.
    imports = {}
    for path in WEB.glob('*.js'):
        code = path.read_text('utf8').replace("from './", "from 'mt/")
        imports['mt/'+path.name] = 'data:text/javascript;base64,' + encode(code.encode())
    page = (WEB/'index.html').read_text('utf8')
    page = re.sub('<link .*?>','',page)
    page = page.replace('/wordmark.svg','data:image/svg+xml;base64,'+encode((WEB/'wordmark.svg').read_bytes()))
    css = (WEB/'ui.css').read_text('utf8') + """
    header,#rematch,#share {display:none}
    .shell {width:calc(100% - 24px)}
    @media(min-width:881px){.columns{height:calc(100dvh - 126px);min-height:495px}}
    @media(max-width:880px){#inspector{height:530px}}
    """
    page = page.replace('</head>', '<style>'+css+'</style></head>')
    page = page.replace('<script type="module" src="/app.js"></script>',
        '<script type="importmap">'+json.dumps(dict(imports=imports))+'</script>'
        '<script>window.mindtraceReplay=parent.hubReplay</script>'
        '<script type="module">import "mt/app.js"</script>')
    meta = dict(match=catalog_entry(match), arena=load(match/'arena.json'), chunk=CHUNK, page=page)
    (out/'desk.js').write_text('window.hubDesk='+json.dumps(meta,ensure_ascii=False)+';\n', encoding='utf8')


if __name__ == '__main__':
    export_data()
    export_ui()
