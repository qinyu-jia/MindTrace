"""Isolated native multiplayer demo compatibility probe (ViZDoom 1.3.3)."""
import hashlib
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from mindtrace.arena import Arena
from mindtrace.simulation import IDLE, Simulation, VAR, vz


def capture(s):
    return ([float(x) for x in s.game_variables[:11]], hashlib.sha256(s.screen_buffer.tobytes()).hexdigest())


def record(directory):
    Arena().build(directory/'arena.wad')
    observed={}
    sim=Simulation(directory,3,42,custom=False,record=True)
    if '--no-prediction' in sys.argv:
        for g in sim.clients:
            g.add_game_args('+cl_noprediction 1')
    with sim:
        recording=sim.clients[0].is_recording_episode()
        print('Recording',recording, flush=True)
        for i in range(50):
            states=sim.states()
            observed[states[0].tic]={int(s.game_variables[0])+1:capture(s) for s in states}
            sim.advance([[int(i%2==0),22+j*5,0,2+3*j,*IDLE[4:]] for j in range(3)],2)
    print('Captured tics', min(observed),max(observed), 'files',list(directory.glob('*')))
    return observed


def replay(directory,path,player):
    result={}
    game=vz.DoomGame()
    game.set_doom_scenario_path(str(directory/'arena.wad'))
    game.set_doom_config_path(str(directory/'playback.ini'))
    game.set_doom_map('map01')
    game.set_window_visible(False)
    game.set_sound_enabled(False)
    game.set_console_enabled(False)
    game.set_render_hud(False)
    game.set_render_crosshair(True)
    game.set_render_messages(False)
    game.set_screen_resolution(vz.ScreenResolution.RES_400X300)
    game.set_screen_format(vz.ScreenFormat.RGB24)
    game.set_available_game_variables([getattr(vz.GameVariable,k) for k in VAR])
    game.set_mode(vz.Mode.PLAYER)
    game.set_seed(42)
    game.set_episode_timeout(0)
    try:
        game.init()
        game.replay_episode(str(path),player)
        for i in range(120):
            if game.is_episode_finished():
                break
            s=game.get_state()
            if s is None:
                break
            result[s.tic]=capture(s)
            game.advance_action()
    finally:
        game.close()
    return result


def run(directory):
    observed=record(directory)
    demo=next(directory.glob('*.lmp'))
    print('native size',demo.stat().st_size,flush=True)
    for player in [1,2,3]:
        results=replay(directory,demo,player)
        overlap=sorted(set(observed)&set(results))
        print('Replay',player, len(results),len(overlap))
        if not overlap:
            continue
        shifted={}
        for dx in range(-4,5):
            shifted[dx] = sum(results.get(t+dx)==observed[t][player] for t in overlap)
        diff=next((t for t in overlap if results[t]!=observed[t][player]),None)
        print("first diff",diff,"exact shift",shifted)
        if diff:
            print("live",observed[diff][player][0],"demo",results[diff][0])
            print("at tic 95",observed[95][player][0],"demo",results[95][0])
        print('Exact vars',sum(results[t][0]==observed[t][player][0] for t in overlap),
              'pixels',sum(results[t][1]==observed[t][player][1] for t in overlap),flush=True)


if __name__=='__main__':
    with TemporaryDirectory(prefix='demo-check-',dir=ROOT/'tools') as tmp:
        try:
            os.chdir(tmp)
            run(Path(tmp))
        finally:
            os.chdir(ROOT)


