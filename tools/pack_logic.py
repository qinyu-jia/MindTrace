"""Create the GitHub Pages directory and a separate, self-contained exhibit."""
from base64 import b64encode
from html import escape
from pathlib import Path
import re
import shutil
from tools.export_workbench import ROOT, OUT, export_ui
from tools.story_exhibit import publish_story, offline_story


def journal():
    """Keep the source journal intact. Only the exhibit has reading aids."""
    text = (OUT.parent/'ideas.html').read_text('utf8')
    text = text.replace('<title>MindTrace · 思维轨迹</title>', '<title>原始手记 · MindTrace</title>')
    text = re.sub(r'<p><a href="http://127[^\n]*?</p>',
                  '<p><small>这里原有两条早期录像链接，仅在开发机上可用。'
                  '下文保留了我们重读录像后的修正。</small></p>', text)
    text = text.replace('</style>', """
    html{scroll-padding-top:4rem}body{overflow-wrap:anywhere}
    .return{position:sticky;top:0;background:#fff;display:flex;align-items:center;
      justify-content:space-between;padding:.8rem 0;border-bottom:1px solid #e4e8ef;
      font:14px/1.6 system-ui,sans-serif;z-index:2}
    .return a,.contents a{color:#1a58c2;text-decoration:none}
    .return a:hover,.contents a:hover{text-decoration:underline}
    .contents{font-size:15px;color:#566275;margin:1.7rem 0 2.3rem}
    .contents nav{display:flex;gap:.25rem 1.25rem;flex-wrap:wrap}
    .table-scroll{overflow-x:auto}
    </style>""")
    text = text.replace('<main>', '''<nav class="return"><a href="index.html">← MindTrace</a>
      <a href="index.html#evidence">进入工作台 ↗</a></nav>
    <aside class="contents">
      <b>HOW IT TOOK SHAPE　/　原始手记</b>
      <p>这份手记从第一次设想到第二次邀请，按当时的顺序写下。早期例子是设想，后面的实录也让我们改过口。</p>
      <nav><a href="#begin">一片草地</a><a href="#trace">一只血包</a>
      <a href="#handover">第一场比赛之前</a><a href="#second-look">写反的两个动词</a>
      <a href="#a-career">一百名选手</a><a href="#second-invitation">第二封邀请</a></nav>
    </aside><main id="begin">''')
    return re.sub(r'(<table\b.*?</table>)', r'<div class="table-scroll">\1</div>', text, flags=re.S)


def embed_journal(page, notes):
    # A modal preserves the selected player, tick and inspector on return.
    notes = re.sub(r'<nav class="return">.*?</nav>', '', notes, flags=re.S)
    # Fragment URLs in srcdoc resolve against the outer file in some browsers.
    notes = notes.replace('</main>', '''</main>
    <script>
      for(const a of document.querySelectorAll('.contents a'))a.onclick=e=>{
        e.preventDefault();document.getElementById(a.hash.slice(1)).scrollIntoView();
      };
    </script>''')
    dialog = '''<dialog id="notesDialog" style="padding:0;border:0;border-radius:14px;width:min(880px,96vw);height:94dvh">
      <form method="dialog" style="padding:12px 20px;text-align:right;border-bottom:1px solid #e4e8ef">
        <button style="color:#1a58c2;font:inherit;cursor:pointer;background:white;border:0">返回 MindTrace　×</button>
      </form>
      <iframe title="原始手记" style="display:block;border:0;width:100%;height:calc(100% - 56px)" srcdoc="''' + escape(notes) + '''"></iframe>
    </dialog>
    <script>
      for(const a of document.querySelectorAll('a[href="#notesDialog"]'))a.onclick=e=>{
        e.preventDefault();window.hubReplay?.pause?.();document.getElementById('notesDialog').showModal();
      };
    </script>'''
    return page.replace('href="ideas.html"', 'href="#notesDialog"').replace('</body>', dialog+'\n</body>')


def embed_story(page, story):
    dialog = '''<dialog id="storyDialog" style="padding:0;border:none;width:96vw;height:96dvh;border-radius:12px">
    <form method="dialog" style="height:42px;display:flex;justify-content:end">
      <button style="background:white;color:#1a58c2;border:0;padding:0 18px;cursor:pointer">返回 MindTrace　×</button>
    </form>
    <iframe allowfullscreen title="设计手记" style="border:0;width:100%;height:calc(100% - 42px)"></iframe></dialog>
    <template id="storySource">''' + escape(story) + '''</template>
    <script>
      const storyModal=document.getElementById('storyDialog'), storyFrame=storyModal.querySelector('iframe');
      for(const link of document.querySelectorAll('a[href="#storyDialog"]'))link.onclick=e=>{
        e.preventDefault();window.hubReplay?.pause?.();storyModal.showModal();
        if(!storyFrame.srcdoc) storyFrame.srcdoc=document.getElementById('storySource').content.textContent;
      };
      storyModal.onclose=()=>storyFrame.contentDocument?.querySelector('video')?.pause();
      window.addEventListener('message',e=>{
        if(e.source!==storyFrame.contentWindow||!e.data?.journalLink)return;
        storyModal.close();
        if(e.data.journalLink==='ideas.html')document.getElementById('notesDialog').showModal();
        else document.querySelector(e.data.journalLink.includes('#')?'#evidence':'#top').scrollIntoView();
      });
    </script>'''
    return page.replace('href="mindtrace-final.html"', 'href="#storyDialog"').replace('</body>',dialog+'\n</body>')


def pack():
    export_ui()
    shutil.copyfile(ROOT/'docs/verification/hub-plan.png', OUT/'plan.png')
    page = (OUT.parent/'mindtrace-logic-v2.html').read_text('utf8')
    notes = journal()
    assert all(host not in page + notes for host in ('127.0.0.1','localhost','file:///'))
    target = ROOT/'publish'/'mindtrace'
    target.mkdir(parents=True,exist_ok=True)
    public = page.replace('    desk.srcdoc=page;', '''
    const media=publicFootage(match.fps,match.frames);
    replay.frame=media.frame;
    media.prefetch('P1',439);
    desk.srcdoc=page;''')
    public = public.replace('    const desk = document.getElementById', (ROOT/'web/footage-public.js').read_text('utf8')+'\n    const desk = document.getElementById')
    assert 'function publicFootage' in public
    assert len(list((target/'footage').glob('P*-*.mp4'))) == 60, 'Run tools.web_footage first'
    (target/'index.html').write_text(public, encoding='utf8')
    (target/'ideas.html').write_text(notes.replace('<a href="index.html#evidence">',
        '<a href="mindtrace-final.html">设计手记 ↗</a><a href="index.html#evidence">'), encoding='utf8')
    story = publish_story(target)
    shutil.copytree(OUT, target/'hub-desk', dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('P*-*.js'))
    (target/'.nojekyll').touch()
    page = embed_journal(page, notes)
    page = embed_story(page, offline_story(story, target))
    page = page.replace('hub-desk/plan.png','data:image/png;base64,'+b64encode((OUT/'plan.png').read_bytes()).decode())
    head, tail = page.split('<script src="hub-desk/desk.js"></script>')
    dest = Path.home()/'Downloads'/'MindTrace-workbench-offline.html'
    with dest.open('w',encoding='utf8') as output:
        output.write(head)
        for data in [OUT/'desk.js',*sorted(OUT.glob('P*.js'))]:
            output.write('<script>')
            output.write(data.read_text('utf8').replace('</script>',r'<\/script>'))
            output.write('</script>\n')
        output.write(tail)
    print(dest)


if __name__ == '__main__':
    pack()
