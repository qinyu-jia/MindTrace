"""Build the static Logic exhibit with no dependency on the local API."""
import argparse
import csv
import json
import shutil
import subprocess
from tools.export_workbench import ROOT, HOME, encode, stream, export_ui, catalog_entry, offsets
from tools.pack_logic import journal, embed_journal, embed_story
from tools.story_exhibit import publish_story, offline_story

SRC = ROOT/'tools/logic_v3'
DEST = ROOT/'neoevo/logic-v3'
LAB = ROOT/'experiments/v3-live'
PUBLIC = ROOT/'publish/mindtrace'
MATCH = HOME/'20261221-125903-2e1762'


def records(table):
    with (LAB/'report'/f'{table}.csv').open(encoding='utf-8-sig') as f:
        yield from csv.DictReader(f)


def media(ffmpeg):
    path = DEST/'footage'
    path.mkdir(exist_ok=True, parents=True)
    m = catalog_entry(MATCH)
    assert m['frames'] == 788 and m['fps'] == 17.5
    for p in m['players']:
        seat = p['id']
        chunks = [path/f'{seat}-{i}.mp4' for i in range(12)]
        if ffmpeg:
            subprocess.run([ffmpeg,'-loglevel','error','-y','-f','mjpeg','-framerate','35/2',
                '-i',str(MATCH/(seat+'.jpgs')),'-c:v','libx264','-crf','25','-pix_fmt','yuv420p',
                '-bf','0','-g','14','-sc_threshold','0','-preset','fast','-f','segment',
                '-segment_time','4','-reset_timestamps','1',str(path/(seat+'-%d.mp4'))],check=True)
        if not all(x.exists() and x.stat().st_size for x in chunks):
            raise FileNotFoundError("Rebuild missing segments with --ffmpeg path/to/ffmpeg")
        (DEST/(seat+'.js')).write_text(f"hubData.{seat}='{encode(stream(MATCH,seat))}';",'ascii')
    export_ui(MATCH, DEST)
    idx = offsets(MATCH,'P1')
    with (MATCH/'P1.jpgs').open('rb') as video:
        for t in (429,489,573,1289,1323):
            a,b = idx[(t-1)//2:(t-1)//2+2]
            video.seek(a)
            (DEST/f'{t}.jpg').write_bytes(video.read(b-a))


def data():
    curves = {}
    for r in records('drives'):
        person = curves.setdefault(r['model'],{}).setdefault(r['name'],{})
        curve = person.setdefault(r['kind'],[None]*100)
        curve[int(r['round'])-1] = round(float(r['final'])*100, 4)
    assert len(curves)==4 and all(len(g)==4 and all(len(p)==4 and all(None not in c for c in p.values()) for p in g.values()) for g in curves.values())
    result = json.loads((LAB/'beacon/recheck.json').read_bytes())
    assert result['match']==MATCH.name and result['through']==1323
    scores = {}
    for t in result['trials']:
        scores[t['remove'] or 0] = [next(a['score'] for a in t['ranking'] if a['target']==key)
                                    for key in ('Chaingun@-800,-368',None)]
    episode, = [r for r in records('episodes') if r['match']=='20261221-132400-7715aa'
                and r['seat']=='P2' and r['tic']=='1267' and r['kind']=='交战']
    return json.dumps(dict(curves=curves,scores=scores,engage={k:float(episode[k]) for k in
                      ('before','after','P','F','C','rate')}),ensure_ascii=False,separators=(',',':'))


def portable(page, story):
    """Package the same data for a classroom without a network connection."""
    stills = {p.stem:'data:image/jpeg;base64,'+encode(p.read_bytes()) for p in DEST.glob('*.jpg')}
    sources = ['window.hubData={};window.stills='+json.dumps(stills)+';']
    for js in [DEST/'desk.js', *sorted(DEST.glob('P?.js'))]:
        sources.append(js.read_text('utf8').replace('</script>',r'<\/script>'))
    videos = [f'<script type="application/octet-stream" id="clip-{p.stem}">{encode(p.read_bytes())}</script>'
              for p in sorted((DEST/'footage').glob('*.mp4'))]
    page = page.replace('src="logic-v3/1323.jpg"', 'src="'+stills['1323']+'"')
    source = "const source=location.protocol==='file:'?Promise.resolve(path):"
    assert source in page
    page = page.replace(source, """const video=document.getElementById('clip-'+key);
      const source=video?Promise.resolve(new Blob([Uint8Array.from(atob(video.textContent),c=>c.charCodeAt(0))],
        {type:'video/mp4'})):""")
    page = embed_story(embed_journal(page,journal()),offline_story(story,PUBLIC))
    archive = ''.join(videos)+'<script>'+'\n'.join(sources)+'</script>'
    (PUBLIC.parent/'MindTrace-V3-offline.html').write_text(page.replace('<!--ARCHIVE-->',archive),'utf8')


def build(ffmpeg=None):
    media(ffmpeg)
    public_js = (ROOT/'web/footage-public.js').read_text('utf8').replace("'footage/'","'logic-v3/footage/'")
    page = (SRC/'index.html').read_text('utf-8-sig')
    for k,v in {'MARK':(ROOT/'web/wordmark.svg').read_text('utf8'),
                'STYLE':(SRC/'style.css').read_text('utf-8-sig'),
                'DATA':data(), 'APP':public_js+'\n'+(SRC/'app.js').read_text('utf-8-sig')}.items():
        page = page.replace('<!--'+k+'-->',v)
    assert not any(host in page for host in ('127.0.0.1','localhost','file:///'))
    (DEST.parent/'mindtrace-logic.html').write_text(page,'utf8')
    PUBLIC.mkdir(parents=True,exist_ok=True)
    shutil.copytree(DEST,PUBLIC/'logic-v3',dirs_exist_ok=True)
    (PUBLIC/'ideas.html').write_text(journal(),'utf8')
    story = publish_story(PUBLIC)
    (PUBLIC/'index.html').write_text(page,'utf8')
    (PUBLIC/'.nojekyll').touch()
    portable(page,story)
    print(PUBLIC)


if __name__=='__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('--ffmpeg',help='encode or replace video segments')
    build(cli.parse_args().ffmpeg)

