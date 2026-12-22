import tempfile,os
from pathlib import Path
from mindtrace.arena import Arena
from mindtrace.simulation import Simulation,VAR,IDLE
from PIL import Image
with tempfile.TemporaryDirectory() as tmp:
    folder=Path(tmp)
    Arena().build(folder/'arena.wad')
    with Simulation(folder,3,42) as sim:
        for i in range(50):
            states=sim.states()
            if i in [0,1,2,5,20,49]:
                print(i, [s.tic for s in states], sim.clients[0].get_episode_time())
                for j,s in enumerate(states):
                    print(dict(zip(VAR,s.game_variables)) if i==0 else s.game_variables[:10])
                    if i==0:
                        print([(m.object_name,m.object_id,round(m.object_position_x),round(m.object_position_y),m.value) for m in s.labels])
                        Image.fromarray(s.screen_buffer).save(f'docs/check{j}.jpg')
            sim.advance([[1,35,0,5,*IDLE[4:]] for s in states],2)


