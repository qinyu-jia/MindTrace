"""The only bridge from engine truth to a participant's observation."""
from __future__ import annotations

from math import atan2, degrees, dist
import numpy as np

WEAPONS={1:'拳头',2:'手枪',3:'霰弹枪',4:'机枪',5:'火箭筒',6:'等离子枪',7:'BFG'}
PICKUPS={
    'Medikit':('medkit','医疗包',0),'Stimpack':('medkit','小血包',0),
    'Shotgun':('weapon','霰弹枪',3),'Chaingun':('weapon','机枪',4),
    'RocketLauncher':('weapon','火箭筒',5),'GreenArmor':('armor','护甲',0),
    'Shell':('ammo','霰弹',3),'RocketAmmo':('ammo','火箭弹药',5),
    'Clip':('ammo','弹匣',2),'Rocket':('rocket','飞行火箭',5),
}


def xy(p):
    return p['x'],p['y']


def bearing(a,b):
    return degrees(atan2(b[1]-a[1],b[0]-a[0]))%360


def delta(a,b):
    return (a-b+180)%360-180


def sector(a,b,yaw):
    if dist(a,b)<.05:
        return None
    return round((yaw+45*round(delta(bearing(a,b),yaw)/45))%360,1)


def injury(hp,levels=(25,50,75)):
    return ('重伤','明显受伤','轻伤','健康')[sum(hp>b for b in levels)]


def player(s,i,last):
    v=s.game_variables.tolist()
    hp=int(v[4])
    dead=bool(v[8])
    life=1 if not last else last['life']+int(last['dead'] and not dead)
    return dict(id=f'P{i+1}',slot=int(v[0])+1,x=round(v[1],3),y=round(v[2],3),
                vx=round(v[14],2),vy=round(v[15],2),yaw=round(v[3],2)%360,
                hp=max(0,hp),armor=int(v[5]),weapon=int(v[6]),ammo=int(v[7]),
                dead=dead,life=life,frags=int(v[9]),deaths=int(v[10]),
                hits=int(v[11]),damage=int(v[12]),taken=int(v[13]),
                weapons={str(k):int(v[22+k]) if k>1 else -1 for k in range(1,8) if v[15+k]})


def vision(state,me,world,arena):
    if me['dead']:
        return []
    out=[]
    # A label's metadata alone is insufficient. Require rendered pixels too.
    pixels=set(np.unique(state.labels_buffer).tolist())
    for l in state.labels:
        cls=l.object_name
        if cls not in PICKUPS and cls!='DoomPlayer':
            continue
        if not l.value or l.value not in pixels:
            continue
        x,y=round(l.object_position_x,2),round(l.object_position_y,2)
        if not arena.visible(xy(me),(x,y)):
            continue
        entry=dict(x=x,y=y,yaw=round(l.object_angle,1),vx=round(l.object_velocity_x,2),
                   vy=round(l.object_velocity_y,2),injury='',weapon=0)
        if cls=='DoomPlayer':
            # Engine label indices differ by camera. Associate by visible geometry only.
            other=min(world,key=lambda p:dist((x,y),xy(p)))
            if other is me or other['dead'] or dist((x,y),xy(other))>10:
                continue
            key=other['id']
            entry.update(id=key,kind='enemy',name='选手 '+key,weapon=other['weapon'],
                         injury=injury(other['hp']))
        else:
            k,name,w=PICKUPS[cls]
            key=f'R{l.object_id}' if k=='rocket' else f'{cls}@{round(x)},{round(y)}'
            entry.update(id=key,kind=k,name=name,weapon=w)
        out.append(entry)
    return out


def truth_events(raw,world,prev,tic,enhanced):
    ids={p['slot']:p['id'] for p in world}
    out=[]
    names={'fire':'开火','damage':'伤害','explosion':'爆炸','death':'阵亡','spawn':'出生',
           'pickup':'拾取','projectile':'弹丸','hit':'命中','respawn':'重生','shot':'实际开火'}
    for e in raw:
        typ=e['kind']
        out.append(dict(tic=e['tic'],type=typ,name=names.get(typ,typ),
                        actor=ids.get(e['actor']),target=ids.get(e['target']),
                        x=e['x'],y=e['y'],amount=e.get('amount',0),raw=e))
    for me,last in zip(world,prev):
        if not last:
            continue
        def add(kind,amount=0,target=False):
            out.append(dict(tic=tic,type=kind,name=names[kind],amount=amount,
                            actor=None if target else me['id'],target=me['id'] if target else None,
                            x=me['x'],y=me['y'],derived=True))
        if me['life']!=last['life']:
            add('respawn')
            continue
        if not enhanced:
            if me['taken']>last['taken']:
                add('damage',me['taken']-last['taken'],True)
            if me['damage']>last['damage']:
                add('hit',me['damage']-last['damage'])
            if me['weapon']==last['weapon'] and 0<=me['ammo']<last['ammo'] and not me['dead']:
                add('fire')
        if me['dead'] and not last['dead'] and not any(
                e['type']=='death' and e['target']==me['id'] for e in out):
            add('death',target=True)
    return out


def filter_events(me,visible,events,arena):
    out=[]
    who=me['id']
    recognized={f['id'] for f in visible if f['kind']=='enemy'}
    for e in events:
        k,actor,target=e['type'],e['actor'],e['target']
        point=xy(e)
        def signal(typ,name,yaw=None,n=0,source=None,strength=''):
            out.append(dict(type=typ,tic=e['tic'],name=name,yaw=yaw,amount=n,source=source,
                            strength=strength))
        if k=='shot' and actor==who:
            signal('shot','实际开火')
        elif k in ('explosion','fire','pickup') and not me['dead']:
            if k=='pickup' and actor==who:
                signal(k,'拾取 '+e.get('raw',{}).get('name','物品'))
                continue
            if actor==who and k!='explosion':
                continue
            reach={'explosion':1100,'fire':820,'pickup':240}[k]
            distance=dist(xy(me),point)*(1 if arena.visible(xy(me),point) else 1.8)
            if distance<reach:
                band='近' if distance<reach*.28 else '中' if distance<reach*.62 else '远'
                signal('sound',{'fire':'枪声','explosion':'爆炸声','pickup':'拾取声'}[k],
                       sector(xy(me),point,me['yaw']),strength=band)
        elif k=='damage':
            if target==who:
                raw=e.get('raw',{})
                yaw=None
                if raw and raw.get('origin_valid',True):
                    vic=(raw['vx'],raw['vy'])
                    if not raw.get('splash') and (raw.get('dx',0) or raw.get('dy',0)):
                        point=(vic[0]-raw['dx'],vic[1]-raw['dy'])
                    yaw=sector(vic,point,raw['yaw'])
                # Only frontal, directly witnessed hits can be attributed privately.
                seen=actor in recognized and not raw.get('splash') and yaw is not None
                signal('hurt','受伤',yaw,e['amount'],actor if seen else None)
            elif actor==who:
                signal('hit','命中',n=e['amount'],source=target if target in recognized else None)
                effective=e.get('raw',{}).get('effective')
                if target in recognized and type(effective) is int and 0<=effective<=e['amount']:
                    out[-1]['effective']=effective
        elif k=='hit' and actor==who:
            signal(k,'命中',n=e['amount'])
        elif k=='death':
            # Explicit match rule: a kill feed identifies the two parties, not their positions.
            if target==who:
                signal('death','阵亡',source=actor if actor!=who else None)
            elif actor==who:
                signal('kill','击杀',source=target)
                # Whole-life total, including the finishing blow. Never add it to hits.
                total=e.get('raw',{}).get('contribution')
                if target and type(total) is int and total>=0:
                    out[-1]['contribution']=total
        elif k=='respawn' and actor==who:
            signal(k,'重生')
    return out


class AbsenceTracker:
    """Require consecutive eligible observations, never just elapsed time."""
    def __init__(self, samples):
        if samples < 1:
            raise ValueError("Missing-item confirmation needs at least one sample")
        self.samples = samples
        self.pending = {}

    def observe(self, memory, visible, me, arena):
        absent = missing_items(memory, visible, me, arena)
        counts = {key: self.pending.get(key, 0) + 1 for key in absent}
        self.pending = {k:n for k,n in counts.items() if n < self.samples}
        return [k for k,n in counts.items() if n >= self.samples], counts


def missing_items(memory,vis,me,arena):
    """Only invalidate near, central, unobstructed sites; peripheral absence proves little."""
    if me['dead']:
        return []
    present={v['id'] for v in vis}
    p=xy(me)
    gone=[]
    for s in memory.recent:
        if s.kind not in ('weapon','ammo','armor','medkit') or s.id in present:
            continue
        q=xy(s.fact)
        d=dist(p,q)
        if d<26 or (48<d<200 and abs(delta(bearing(p,q),me['yaw']))<25 and
                     arena.visible(p,q) and not any(f['kind']=='enemy' and
                     abs(delta(bearing(p,xy(f)),bearing(p,q)))<18 for f in vis)):
            gone.append(s.id)
    return gone

