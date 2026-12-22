"""Parallel ViZDoom clients, synchronized at each captured state."""
from __future__ import annotations
import os
import socket
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER","dummy")
os.environ.setdefault("SDL_AUDIODRIVER","dummy")
import vizdoom as vz
from .commands import CHANNELS, IDLE

ROOT=Path(__file__).resolve().parents[1]
DISTINCT=ROOT/'engine/bin/vizdoom-v2'
V3=ROOT/'engine/bin/vizdoom-v3'
CUSTOM=DISTINCT if DISTINCT.is_file() else ROOT/'engine/bin/vizdoom'
BUTTONS=[getattr(vz.Button, key) for key in CHANNELS]
VAR=['PLAYER_NUMBER','POSITION_X','POSITION_Y','ANGLE','HEALTH','ARMOR',
     'SELECTED_WEAPON','SELECTED_WEAPON_AMMO','DEAD','FRAGCOUNT','DEATHCOUNT',
     'HITCOUNT','DAMAGECOUNT','DAMAGE_TAKEN','VELOCITY_X','VELOCITY_Y',
     *[f'WEAPON{i}' for i in range(1,8)],*[f'AMMO{i}' for i in range(1,8)]]


class Simulation:
    def __init__(self,folder,n,seed,*,custom=True,record=False,distinct=False,v3=False):
        self.folder=Path(folder).resolve()
        self.file=self.folder/'world.jsonl'
        if v3 and (not custom or os.name!='posix' or not os.access(V3, os.X_OK) or not V3.is_file()):
            raise RuntimeError('V3 需要 Linux 自定义引擎，请先运行 bash tools/build-engine-v3.sh')
        self.executable=V3 if v3 else CUSTOM
        self.custom=custom and os.name!='nt' and self.executable.is_file()
        self.distinct=bool(distinct and self.custom and self.executable in (DISTINCT,V3))
        self.pool=ThreadPoolExecutor(max_workers=n)
        self.clients=[]
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.bind(('127.0.0.1',0))
            port=s.getsockname()[1]
        for i in range(n):
            g=vz.DoomGame()
            if self.custom:
                g.set_vizdoom_path(str(self.executable))
                if self.distinct:
                    g.add_game_args('-mt_distinct_starts')
            g.set_doom_scenario_path(str(self.folder/'arena.wad'))
            g.set_doom_config_path(str(self.folder/f'client{i}.ini'))
            g.set_doom_map('map01')
            g.set_window_visible(False)
            g.set_sound_enabled(False)
            g.set_console_enabled(False)
            g.set_render_hud(False)
            g.set_render_crosshair(True)
            g.set_render_messages(False)
            g.set_labels_buffer_enabled(True)
            g.set_screen_resolution(vz.ScreenResolution.RES_400X300)
            g.set_screen_format(vz.ScreenFormat.RGB24)
            g.set_available_game_variables([getattr(vz.GameVariable,k) for k in VAR])
            g.set_available_buttons(BUTTONS)
            g.set_mode(vz.Mode.PLAYER)
            g.set_seed(seed)
            g.set_episode_timeout(0)
            g.add_game_args(f'-port {port} +name MT{i+1} +viz_connect_timeout 12')
            if i==0:
                g.add_game_args(f'-host {n} -deathmatch +timelimit 0 +sv_forcerespawn 1 '
                    '+viz_respawn_delay 1 +sv_noautoaim 1 +sv_spawnfarthest 1 '
                    '+sv_respawnprotect 0 +sv_nojump 1 +sv_weaponstay 0 +sv_itemrespawn 1')
                if record:
                    g.add_game_args('-record mtprobe')
            else:
                g.add_game_args('-join 127.0.0.1')
            self.clients.append(g)

    def __enter__(self):
        self.previous_env = {}
        if self.custom:
            self.previous_env = {k:os.environ.get(k) for k in ('MINDTRACE_EVENTS','LD_LIBRARY_PATH')}
            os.environ['MINDTRACE_EVENTS']=str(self.file)
            deps=ROOT/'engine/deps/usr/lib/x86_64-linux-gnu'
            os.environ['LD_LIBRARY_PATH']=':'.join([str(deps),str(deps/'pulseaudio'),os.environ.get('LD_LIBRARY_PATH','')]).rstrip(':')
        try:
            jobs=[]
            for i,g in enumerate(self.clients):
                if i:
                    time.sleep(.18 if i==1 else .065)
                jobs.append(self.pool.submit(g.init))
            for j in jobs:
                j.result(25)
        except Exception:
            self.close()
            raise
        return self

    def advance(self,actions,step):
        tasks=[self.pool.submit(g.make_action,action,step)
               for g,action in zip(self.clients,actions,strict=True)]
        for j in tasks:
            j.result(timeout=15)

    def close(self):
        jobs=[self.pool.submit(g.close) for g in self.clients]
        try:
            for job in jobs:
                job.result(timeout=8)
        finally:
            self.pool.shutdown()
            for key, previous in self.previous_env.items():
                if previous is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = previous

    def __exit__(self,*exc):
        self.close()

    def states(self):
        states=[g.get_state() for g in self.clients]
        if any(s is None for s in states):
            raise RuntimeError('未到指定时长，对局提前结束')
        tics=[s.tic for s in states]
        if min(tics)!=max(tics):
            raise RuntimeError(f'客户端时间不同步 {tics}')
        return states

