"""Export the archived match for file:// playback. Run with esbuild on PATH."""
import json
import base64
import gzip
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
OUT = ROOT / "neoevo" / "replay"
MATCH = ROOT / "matches" / "20261220-011310-97d4a6"


def pack(path):
    return base64.b64encode(path.read_bytes()).decode("ascii")


def export():
    OUT.mkdir(exist_ok=True)
    manifest = json.loads((MATCH / "manifest.json").read_text("utf8"))
    data = dict(match=manifest, arena=json.loads((MATCH / "arena.json").read_text("utf8")),
                observer=pack(MATCH / "observer.gz"))
    for p in manifest["players"]:
        who = p["id"]
        offsets = json.loads((MATCH / f"{who}.idx").read_text("utf8"))
        frames = (MATCH / f"{who}.jpgs").read_bytes()
        assert len(offsets) == manifest["frames"]+1 and offsets[-1] == len(frames)
        assert len(gzip.decompress((MATCH/f"{who}.gz").read_bytes()).splitlines()) == manifest["frames"]
        data[who] = pack(MATCH / f"{who}.gz")
        shots = [base64.b64encode(frames[a:b]).decode("ascii") for a,b in zip(offsets, offsets[1:])]
        (OUT/f"{who}.js").write_text(f"archiveShots.{who}="+json.dumps(shots), "ascii")
    (OUT/"match.js").write_text("const archiveShots={}, archiveData="+json.dumps(data), "ascii")

    html = (WEB/"index.html").read_text("utf8")
    html = html.replace('href="/','href="../../web/').replace('src="/mark','src="../../web/mark')
    html = html.replace('</head>', '<link rel="stylesheet" href="embed.css"></head>')
    html = html.replace('<script type="module" src="/app.js"></script>',
                        '<script src="match.js"></script><script src="desk.js"></script>')
    (OUT/"index.html").write_text(html,"utf8")

    # Bundle the workbench's actual renderers and transport, excluding session management.
    app = (WEB/"app.js").read_text("utf8")
    def replace_region(start, end, replacement):
        nonlocal app
        i = app.index(start)
        app = app[:i]+replacement+app[app.index(end,i):]
    replace_region("import {api,", "import {indexEvents", "import {help} from './sessions.js';\n")
    replace_region('function empty(', 'function setView(', 'function href(){}\nfunction empty(title){toast(title)}\n')
    replace_region("image.src='/api/", " });\n cache.set", "image.src='data:image/jpeg;base64,'+archiveShots[ui.player.id][i];\n")
    replace_region('function showSetup(', "$('view').onclick", '')
    replace_region("$('archive').onclick", "$('close').onclick", "$('help').onclick=()=>{pause();help()};\n")
    app = app[:app.index("async function start()")] + (OUT/"offline.js").read_text("utf8")
    subprocess.run([shutil.which("esbuild") or "esbuild", "--bundle", "--charset=utf8",
                    "--outfile="+str(OUT/"desk.js")], cwd=WEB, input=app.encode(), check=True)


if __name__ == "__main__":
    export()

