"""One motor policy for every player. Only consumes the player's filtered observations."""
import math
from collections import deque

from .senses import xy, bearing, delta, WEAPONS
from .commands import IDLE, WEAPON_SLOTS


def point(p,angle,length):
    t=math.radians(angle)
    return p[0]+length*math.cos(t),p[1]+length*math.sin(t)


def weapon_choice(me,d):
    # Common motor heuristics. Lower the rocket score in its own splash radius.
    scores={1:1,2:3,3:9 if d<360 else 6,4:8,5:10 if d>195 else -2,6:12,7:11}
    usable=[int(w) for w,n in me['weapons'].items() if n>0 or w=='1']
    return max(usable or [1],key=lambda w:scores.get(w,0))


def dodge(arena,me,vis,aim,move,*,paths=None):
    """Compare both sides with staying on course against a visible projectile ray."""
    p=xy(me)
    threats=[]
    for f in vis:
        if f['kind']!='rocket':
            continue
        x,y=f['x']-p[0],f['y']-p[1]
        u,v=f['vx'],f['vy']
        speed2=u*u+v*v
        if speed2<1:
            continue
        t=-(x*u+y*v)/speed2
        if 0<t<23 and math.hypot(x+t*u,y+t*v)<54:
            threats.append((t,x,y,u,v,f.get('id')))
    if not threats:
        return move,[]
    t,x,y,u,v,rocket=min(threats, key=lambda item: item[:5])
    options=[]
    for name,direction in [('原路线',move),('左',me['yaw']+90),('右',me['yaw']-90)]:
        q=p if direction is None else point(p,direction,min(96,max(38,6*t)))
        open_path=arena.clear(p,q)
        offset=abs((x+p[0]-q[0])*v-(y+p[1]-q[1])*u)/math.hypot(u,v)
        loses=aim and not arena.visible(q,aim)
        score=min(68,offset)-(24 if loses else 0) if open_path else -100
        note=f'离弹道 {offset:.0f}'+(' · 失去射界' if loses else '') if open_path else '受阻'
        options.append((score,direction,f'{name} · {note}'))
        if paths is not None:
            paths.append(dict(name=name, rocket=rocket, eta=t, direction=direction,
                              clearance=offset, open=open_path, losesSight=bool(loses),
                              score=score, chosen=False))
    best=max(options,key=lambda item:item[0])
    if paths is not None:
        paths[options.index(best)]['chosen']=True
    return best[1], [row[2]+(' ✓' if row is best else '') for row in options]


class Body:
    def __init__(self,arena,*,v2=False,check_progress=False,rocket_guard=False):
        self.arena=arena
        self.v2=v2
        self.check_progress=check_progress
        self.rocket_guard=rocket_guard
        self.last=None
        self.attempt=False
        self.history=deque(maxlen=10)
        self.until=-1
        self.switch_at=-100
        self.last_error=0

    def feedback(self,me):
        if not self.last or me['life']!=self.last['life'] or me['dead']:
            self.history.clear()
            self.until=-1
            self.attempt=False
            return '阵亡' if me['dead'] else '出生'
        s=self.last
        result=[]
        if me['weapon']!=s['weapon']:
            result.append('换枪完成')
        if me['hits']>s['hits']:
            result.append('命中')
        if self.attempt:
            d=math.dist(xy(s),xy(me))
            self.history.append(xy(me))
            result.append(f'移动 {d:.1f}')
        else:
            self.history.clear()
        return ' · '.join(result) or '保持'

    def execute(self,obs,plan,step):
        me=obs['self']
        self.last=me
        tic,p,yaw=obs['tic'],xy(me),me['yaw']
        report=dict(move='停留',aim='保持',weapon='待机',feedback=obs['feedback'],dodge=[])
        if self.v2:
            report['paths']=[]
        if me['dead']:
            if self.v2:
                report['trigger']=dict(requested=bool(plan.get('fire')),command=False,
                    reason='阵亡中',error=None,tolerance=None,distance=None,
                    ammo=me['ammo'],preferred=None,switching=False,gates=[])
            return IDLE.copy(),report
        aim=plan.get('look')
        dest=plan.get('destination')
        move=None
        if dest and math.dist(p,dest)>16:
            _,route=self.arena.route(p,dest)
            if route:
                aim=aim or route[0]
                move=bearing(p,route[0])
                report['move']='沿路径绕行' if len(route)>1 else '直达'
            else:
                report['move']='无可行路径'
        stuck = len(self.history)==self.history.maxlen and math.dist(self.history[0],p)<14
        if self.check_progress and stuck:
            # A deliberate reversal can put an active mover back at its start.
            # Only intervene if the whole sample window stayed near this spot.
            stuck = move is not None and all(math.dist(q,p)<14 for q in self.history)
        if stuck:
            self.until=tic+14
            self.history.clear()
            choices=[a for a in range(0,360,30) if self.arena.clear(p,point(p,a,64))]
            heading = move if self.check_progress and move is not None else (move or yaw)
            self.escape=max(choices or [yaw+180],key=lambda a:abs(delta(a,heading)))
        if tic<self.until:
            report['move']='受阻，脱困'
            move=self.escape
        move,reasons=dodge(self.arena,me,obs['visible'],aim if plan['fire'] else None,move,
                           paths=report.get('paths'))
        if reasons:
            report.update(move='避弹',dodge=reasons)
        self.attempt=move is not None
        # Countersteer against Doom's inertia instead of walking through each waypoint.
        speed=min(9,math.dist(p,dest)/8) if dest and not reasons and tic>=self.until else 10
        dx,dy=(0,0) if move is None else point((0,0),move,speed)
        dx-=me['vx']*.86
        dy-=me['vy']*.86
        rad=math.radians(yaw)
        def command(value):
            return round(max(-45,min(45,value*7)))
        forward=command(dx*math.cos(rad)+dy*math.sin(rad))
        right=command(dx*math.sin(rad)-dy*math.cos(rad))
        if move is not None:
            report['move']+=f' · {move%360:.0f}°'
        turn=0
        error=180
        distance=280
        if aim:
            distance=math.dist(p,aim)
            error=delta(bearing(p,aim),yaw)
            turn=max(-20,min(20,-.58*error/step))
            report['aim']=f'方位 {bearing(p,aim):.0f}° · 偏差 {error:+.1f}°'
        w=me['weapon']
        preferred=weapon_choice(me,distance)
        switch=(preferred!=w and tic-self.switch_at>=28) or (
                preferred!=w and w!=1 and me['ammo']<=0 and tic-self.switch_at>=6)
        tolerance=max(2.3,math.degrees(math.atan2(14,distance)))
        aligned=abs(error)<tolerance
        loaded=me['ammo']>0 or w==1
        clear_radius=w!=5 or distance>130
        # A visible target does not guarantee clearance for the projectile.
        # Sweep the near field using the movement hull (16 units) as margin.
        clear_lane = True
        if self.rocket_guard and w==5 and aim and clear_radius:
            clear_lane = all(self.arena.clear(p,point(p,h,130))
                             for h in (yaw,bearing(p,aim)))
        fire=plan['fire'] and not switch and aligned and loaded and clear_radius and clear_lane
        if self.v2:
            # These are command gates, never evidence that the engine fired a shot.
            gates=[
                ('请求开火',bool(plan['fire']),'未请求开火'),
                ('无需换枪',not switch,'本次切换武器'),
                ('有瞄准点',bool(aim),'无瞄准点'),
                ('进入瞄准容差',aligned,'瞄准偏差过大'),
                ('有可用弹药或徒手',loaded,'弹药不足'),
                ('避开火箭近距风险',clear_radius,'目标距离不超过 130'),
            ]
            if self.rocket_guard and w==5 and aim and clear_radius:
                gates.append(('火箭近端通道畅通',clear_lane,'近处墙角有火箭溅射风险'))
            reason=next((why for _,ok,why in gates if not ok),'已生成攻击指令')
            report['trigger']=dict(requested=bool(plan['fire']),command=bool(fire),reason=reason,
                error=error if aim else None,tolerance=tolerance if aim else None,
                distance=distance if aim else None,ammo=me['ammo'],preferred=preferred,
                switching=switch,gates=[dict(label=label,ok=ok) for label,ok,_ in gates])
        label=WEAPONS.get(w,'切换中')
        report['weapon']=label+(' · 开火' if fire else ' · 等待')
        if switch:
            self.switch_at=tic
            report['weapon']='切换至'+WEAPONS[preferred]
        action=[int(fire),forward,right,turn,*[int(switch and preferred==i) for i in WEAPON_SLOTS]]
        return action,report

