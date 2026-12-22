"""Controller evidence must not alter the chosen command."""
import json
from pathlib import Path

import pytest

from mindtrace.archive import read_trace
from mindtrace.arena import Arena
from mindtrace.body import Body, dodge


@pytest.mark.parametrize("hp,weapon,ammo,aim,fire,reason", [
    (0,2,20,(-10,0),True,"阵亡中"),
    (50,2,20,(-10,0),True,"瞄准偏差过大"),
    (50,2,20,None,True,"无瞄准点"),
    (50,2,20,(100,0),False,"未请求开火"),
    (50,2,20,(100,0),True,"已生成攻击指令"),
    (50,5,2,(50,0),True,"本次切换武器"),
    (50,2,0,(150,0),True,"本次切换武器"),
])
def test_trigger_reason(hp,weapon,ammo,aim,fire,reason):
    me=dict(x=0,y=0,vx=0,vy=0,yaw=0,dead=not hp,weapon=weapon,
            ammo=ammo,weapons={'1':-1,str(weapon):ammo})
    action,report=Body(Arena(blocks=[]),v2=True).execute(
        dict(tic=1,self=me,feedback='',visible=[]),dict(fire=fire,look=aim),2)
    trigger=report['trigger']
    assert trigger['command']==bool(action[0])
    assert trigger['reason']==reason
    assert report['paths']==[]


@pytest.mark.parametrize("extra_wall,expected", [
    ([], "右"),
    ([(268,22,320,90)], "左"),
])
def test_dodge_tradeoff(extra_wall,expected):
    paths=[]
    arena=Arena(blocks=[(160,-100,200,-16),*extra_wall])
    rocket=dict(kind='rocket',id='R11',x=-100,y=0,vx=20,vy=0)
    dodge(arena,dict(x=300,y=0,yaw=180),[rocket],(-380,0),None,paths=paths)
    assert len(paths)==3 and all(row['eta']==20 for row in paths)
    assert [r['name'] for r in paths if r['chosen']]==[expected]
    assert paths[1]['losesSight'] and paths[1]['score']==44
    assert paths[2]['open']==(not extra_wall)


def test_v2_motor_matches_legacy_on_recorded_plans():
    home=Path(__file__).resolve().parents[1]/'matches'
    frames=0
    for manifest in home.glob('*/manifest.json'):
        m=json.loads(manifest.read_text(encoding='utf8'))
        if 'schema' in m or not m.get('trace') or not manifest.parent.name.startswith('20261220-01'):
            continue
        arena=Arena(m['map'])
        for role in m['players']:
            old,new=Body(arena),Body(arena,v2=True)
            for row in read_trace(manifest.with_name(role['id']+'.gz')):
                assert old.feedback(row['self'])==new.feedback(row['self'])
                act1,report1=old.execute(row,row['brain'],m['step'])
                act2,report2=new.execute(row,row['brain'],m['step'])
                assert act1==act2
                assert report2.pop('trigger')['command']==bool(act1[0])
                report2.pop('paths')
                assert report1==report2
                frames+=1
    if not frames:
        pytest.skip("No first-generation local recordings")
