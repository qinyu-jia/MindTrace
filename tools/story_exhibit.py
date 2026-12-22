"""Presentation copies only. The original manuscripts and archive stay untouched."""
from base64 import b64encode
from html import escape
from pathlib import Path
import mimetypes
import re
import shutil

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'neoevo'


def map_desk():
    folder = SOURCE/'replay'
    page = (folder/'index.html').read_text('utf8')
    page = re.sub(r'<link [^>]+>', '', page)
    page = page.replace('../../web/ideas','#').replace('../../web/mark.svg','data:,')
    page = re.sub(r'<button data-view="pov".*?</button>', '', page)
    css = (ROOT/'web/ui.css').read_text('utf8') + (folder/'embed.css').read_text('utf8')
    page = page.replace('</head>', '<style>'+css+'</style></head>')
    code = (folder/'desk.js').read_text('utf8')
    code = code.replace('function setView(mode) {', 'function setView(mode) { mode = "map";')
    code = re.sub(r'const shots = new Promise.*?records.set\(id, Promise.all\(\[unpack\(archiveData\[id\]\), world, shots\]',
                  'records.set(id, Promise.all([unpack(archiveData[id]), world]', code, flags=re.S)
    assert 'script.src = id' not in code
    for name, data in [('desk',code), ('match',(folder/'match.js').read_text('utf8'))]:
        page = page.replace(f'<script src="{name}.js"></script>', '<script>'+data.replace('</script>',r'<\/script>')+'</script>')
    return page


def publish_story(target):
    page = (SOURCE/'mindtrace-final.html').read_text('utf8')
    page = page.replace('../docs/story-assets/', 'story-assets/')
    folder = target/'story-assets'
    folder.mkdir(exist_ok=True)
    for asset in set(re.findall(r'story-assets/([\w.-]+)',page)):
        shutil.copyfile(ROOT/'docs/story-assets'/asset, folder/asset)
    page = page.replace('src="replay/index.html"', 'srcdoc="'+escape(map_desk())+'"')
    page = page.replace('MAP01　/　22 秒','首场记录　/　观战地图').replace('回到回声当时的视野与记录','核对回声当时的感知与记忆')
    page = page.replace('他想起了医疗包，决定往那里走。看一眼「身体执行」，他的枪还在朝对手开火。',
                        '他根据记忆选中了医疗包。选中后，这条记忆才从第 7 位前移到第 4 位。移动时，他仍请求向对手开火。')
    page = page.replace('175　回声想起','175　回声选中').replace('Doom Slayer，回声的示意形象','Doom Slayer，角色示意').replace('P2 回声 · 实跑参数','角色参数示例')
    page = page.replace('class="topnav-archive" href="ideas.html">原版手记 ↗','class="topnav-archive" href="index.html#evidence">进入工作台 ↗')
    page = page.replace('<a href="#top">回到开头 ↑</a>', '<a href="index.html">← MindTrace</a>　<a href="#top">回到开头 ↑</a>')
    assert not any(x in page for x in ('localhost','127.0.0.1','../../web/','../docs/'))
    (target/'mindtrace-final.html').write_text(page, encoding='utf8')
    return page


def offline_story(page, target):
    for file in (target/'story-assets').iterdir():
        uri = 'data:'+mimetypes.guess_type(file.name)[0]+';base64,'+b64encode(file.read_bytes()).decode()
        page = page.replace('story-assets/'+file.name,uri)
    page = page.replace('</body>', '''<script>
      for(const a of document.links){
        const href=a.getAttribute('href');
        if(href.startsWith('#'))a.onclick=e=>{e.preventDefault();document.querySelector(href).scrollIntoView()};
        else if(href.startsWith('index.html')||href==='ideas.html')a.onclick=e=>{
          e.preventDefault();parent.postMessage({journalLink:href},'*');
        };
        else {a.target='_blank';a.rel='noopener'}
      }
    </script></body>''')
    return page
