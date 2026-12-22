"""Local match queue and read-only synchronized archive."""
import argparse
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit
from .archive import dumps,save
from .arena import MAPS
from . import career
from .replay import catalog_entry, load, offsets, stream
from .settings import ROOT, HOME, KEYS, new_id

WSL=['wsl.exe','-d','IKTV-EM','--','engine/.linux/bin/python']


def validate(spec):
    if type(spec)!=dict or not isinstance(spec.get('map'),str) or spec['map'] not in MAPS:
        raise ValueError('地图无效')
    for key,lo,hi in [('seed',0,2147483647),('seconds',10,120)]:
        if type(spec.get(key))!=int or not lo<=spec[key]<=hi:
            raise ValueError('时长或种子超出范围')
    players=spec.get('players')
    if type(players)!=list or not 2<=len(players)<=5:
        raise ValueError('请配置 2 至 5 人')
    spec_out = {key: spec[key] for key in ('map', 'seconds', 'seed')}
    key = spec.get('career')
    if key == 'new':
        name = spec.get('career_name', '')
        if not isinstance(name, str) or len(name.strip()) > 32:
            raise ValueError('生涯名最多 32 个字符')
        spec_out.update(career=key, career_name=name.strip())
    elif key is not None:
        previous = career.latest(HOME, key)
        return dict(**spec_out, career=key, previous=previous['id'], model=career.model_for(spec, previous),
                    players=career.resolve_players(previous, players))
    out=[]
    for p in players:
        if type(p)!=dict or type(p.get('name'))!=str or not 1<=len(p['name'].strip())<=12:
            raise ValueError('名字应为 1 至 12 个字符')
        t=p.get('traits')
        if type(t)!=dict or set(t)!=set(KEYS) or not all(type(x) in (int,float) and 0<=x<=1 for x in t.values()):
            raise ValueError('性格参数无效')
        out.append(dict(name=p['name'].strip(),traits=t))
    return dict(**spec_out, players=out, model=career.model_for(spec))


def manifests():
    for path in sorted(HOME.glob('*/manifest.json'),reverse=True):
        try:
            m=catalog_entry(path.parent)
            if m:
                yield m
        except (ValueError,KeyError,OSError):
            continue


class Scheduler:
    def __init__(self):
        self.lock=threading.Lock()
        self.status={'id':'','state':'idle','progress':0,'error':''}

    def start(self,spec):
        with self.lock:
            if self.status['state']=='running':
                raise ValueError('已有一局正在进行')
            key=new_id()
            folder=HOME/key
            if shutil.disk_usage(ROOT).free < 1024**3:
                raise ValueError('可用空间不足 1 GB，请先留出录像空间。')
            folder.mkdir(parents=True)
            save(folder/'spec.json',spec)
            self.status=dict(id=key,state='running',progress=0,error='')
            threading.Thread(target=self.worker,args=(folder,),daemon=True).start()
            return key

    def worker(self,folder):
        status=self.status
        try:
            enhanced=os.name=='nt' and any((ROOT/'engine/bin'/name).is_file()
                                           for name in ('vizdoom-v2', 'vizdoom', 'vizdoom-v3'))
            cmd=(WSL if enhanced else [sys.executable])+[
                '-m','mindtrace.run','--folder',folder.relative_to(ROOT).as_posix()]
            flags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0
            with (folder/'run.log').open('wb') as out:
                result=subprocess.run(cmd,cwd=ROOT,stdout=out,stderr=subprocess.STDOUT,
                                      timeout=480,creationflags=flags)
            if result.returncode or not (folder/'manifest.json').exists():
                raise RuntimeError('模拟未完成，请查看 matches/'+folder.name+'/run.log')
            status.update(state='done',progress=1)
        except Exception as exc:
            status.update(state='error',error=str(exc))

    def current(self):
        s=self.status.copy()
        if s['state']=='running':
            try:
                s['progress']=load(HOME/s['id']/'progress.json')['progress']
            except (OSError,ValueError):
                pass
        return s


JOBS=Scheduler()


class Server(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'

    def log_message(self,*args):
        pass

    def answer(self,data,kind='application/json',status=200,cache=False,compressed=False):
        if not isinstance(data,bytes):
            data=dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type',kind)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','private,max-age=3600' if cache else 'no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        if compressed:
            self.send_header('Content-Encoding','gzip')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        try:
            self.route(urlsplit(self.path).path)
        except (FileNotFoundError,IndexError):
            self.answer({'error':'档案不存在'},status=404)
        except (ValueError, KeyError, EOFError):
            self.answer({'error':'档案缺损或时间不同步'},status=422)
        except (ConnectionError,TimeoutError):
            pass

    def route(self,url):
        if url=='/api/careers':
            return self.answer(career.careers(HOME))
        if url=='/api/status':
            return self.answer(JOBS.current())
        if url=='/api/matches':
            return self.answer(list(manifests()))
        match=re.fullmatch(r'/api/matches/(\d{8}-\d{6}-[a-f0-9]{6})/(P[1-5]|arena)(?:/(\d{1,5})\.jpg)?',url)
        if match:
            key,who,index=match.groups()
            folder=HOME/key
            if not (folder/'manifest.json').exists():
                raise FileNotFoundError()
            if who=='arena':
                return self.answer(load(folder/'arena.json'))
            if index is None:
                return self.answer(stream(folder,who),compressed=True,cache=True)
            pos=offsets(folder,who)
            n=int(index)
            begin,end=pos[n],pos[n+1]
            with (folder/f'{who}.jpgs').open('rb') as f:
                f.seek(begin)
                return self.answer(f.read(end-begin),'image/jpeg',cache=True)
        if url=='/ideas':
            return self.answer((ROOT/'neoevo/ideas.html').read_bytes(),'text/html; charset=utf-8')
        if url=='/':
            url='/index.html'
        if re.fullmatch(r'/[A-Za-z0-9_.-]+\.(js|css|html|svg|woff2|png)',url):
            item=ROOT/'web'/url[1:]
            mime={'.js':'text/javascript','.css':'text/css','.html':'text/html; charset=utf-8'}
            return self.answer(item.read_bytes(),mime.get(item.suffix,mimetypes.guess_type(url)[0]))
        self.answer({'error':'无此资源'},status=404)

    def do_POST(self):
        self.close_connection=True
        hosts={f'{h}:{self.server.server_port}' for h in ('127.0.0.1','localhost')}
        if (self.path!='/api/run' or self.headers.get('Host') not in hosts or
            self.headers.get('Origin','http://'+self.headers['Host']) not in {'http://'+h for h in hosts}
            or self.headers.get_content_type()!='application/json'):
            return self.answer({'error':'仅接受本机网页请求'},status=403)
        try:
            n=int(self.headers['Content-Length'] or '0')
            if not 0<n<=16384:
                raise ValueError('请求大小无效')
            spec=validate(json.loads(self.rfile.read(n)))
            return self.answer(dict(id=JOBS.start(spec)),status=202)
        except (ValueError,TypeError,OSError) as e:
            self.answer({'error':str(e)},status=400)


def main():
    career.recover(HOME)
    ap=argparse.ArgumentParser()
    ap.add_argument('--port',type=int,default=8765)
    ap.add_argument('--open',action='store_true')
    args=ap.parse_args()
    url=f'http://127.0.0.1:{args.port}/'
    with ThreadingHTTPServer(('127.0.0.1',args.port),Server) as http:
        print(f'MindTrace {url}',flush=True)
        if args.open:
            webbrowser.open(url)
        http.serve_forever()


if __name__=='__main__':
    main()

