"""Generate original flat arenas and their matching static visibility graph."""
from __future__ import annotations

import heapq
import math
import struct
from functools import lru_cache
from pathlib import Path


def paired(rectangles):
    """Rotate the western half by 180 degrees about the centre of the yard."""
    return rectangles + [(-r,-t,-l,-b) for l,b,r,t in rectangles]


MAPS = {
    'map01': [(-240,-64,-144,96), (144,-96,240,64),
              (-48,144,48,208), (-48,-208,48,-144)],
    'map02': [(-280,-196,-210,80), (-210,16,-96,80),
              (210,-80,280,196), (96,-80,210,-16), (-36,120,36,168),
              (-36,-168,36,-120)],
    # Open freight yard. Break up the long perimeter lanes without closing
    # the bypasses. Staggered platforms give the centre two oblique exits.
    'map03': paired([
        (-944, 336, -624, 512), (-944,  16, -832, 224),
        (-992,-480, -848,-192), (-736,-480, -416,-368),
        (-640, -96, -512, 176), (-512, 416, -368, 640),
        (-320, 160,  -64, 272), (-304,-256, -176, -64),
        (-160,-608,   48,-480), (-1120,-48,-1040,  64),
    ]),
    # Two loading sheds, bent alleys and an open transfer bay. Adjacent
    # rectangles share faces; the WAD uses only the exposed perimeter.
    'map04': paired([
        (-1024,112,-976,624), (-976,576,-832,624),
        (-704,576,-464,624), (-512,448,-464,576),
        (-976,112,-752,160), (-624,112,-464,160), (-512,160,-464,304),
        (-832,288,-688,384),
        (-976,-496,-928,-64), (-928,-496,-752,-448),
        (-800,-272,-608,-176), (-656,-176,-608,-16),
        (-576,-624,-528,-368), (-528,-416,-368,-368),
        (-336,-224,-288,144), (-288,96,-176,144),
        (-320,304,-80,352), (-128,352,-80,528),
        (-320,512,-240,688), (-160,-176,-64,-96),
    ]),
}
SPAWNS = [(-424, -192, 45), (424, 192, 225), (424, -192, 135),
          (-424, 192, 315), (0, -288, 90), (0, 288, 270),
          (432,0,180),(-432,0,0)]
ITEMS = [(0, 0, 2003), (-352, 0, 2001), (352, 0, 2001), (112, 236, 2002),
         (-112,-236,2002), (320,236,2012), (-320,-236,2012),
         (-112, 200, 2011), (112, -200, 2011), (-400,128,2008),
         (400,-128,2008), (0, 80, 2018), (0, -80, 2010)]

YARD_STARTS = [(-1056,640,315), (1056,-640,135), (-1024,-640,45), (1024,640,225),
               (-752,16,0), (752,-16,180), (-256,560,270), (256,-560,90)]
YARD_SUPPLIES = [
    (-784,608,2001), (-704,-256,2002), (-304,352,2011),
    (-1040,256,2012), (-544,-624,2012), (-400,32,2008),
    (-752,-56,2008), (-320,-608,2001), (-208,16,2011),
    (-672,272,2018), (-64,-352,2010), (-400,-272,2007),
]
YARD_ITEMS = [(0,0,2003), *YARD_SUPPLIES,
              *((-x,-y,k) for x,y,k in YARD_SUPPLIES)]

HUB_STARTS = [(-904,496,315),(-1072,-608,45),(-432,-560,0),(-416,224,315)]
HUB_STARTS += [(-x,-y,(yaw+180)%360) for x,y,yaw in HUB_STARTS]
HUB_GEAR = [(-896,232,2001),(-672,496,2012),(-1088,-128,2011),
            (-800,-368,2002),(-736,48,2008),(-720,-592,2012),
            (-384,416,2018),(-208,240,2001),(-416,-80,2007),
            (-144,-320,2011),(-96,672,2008),(-160,16,2010)]
HUB_ITEMS = [(0,0,2003), *HUB_GEAR, *((-x,-y,k) for x,y,k in HUB_GEAR)]


def edges(r):
    x,y,u,v=r
    return [(x,y,x,v),(x,v,u,v),(u,v,u,y),(u,y,x,y)]


def perimeter(blocks):
    """Split at shared endpoints and cancel opposite faces of touching solids."""
    lines = [line for rect in blocks for line in edges(rect)]
    result = {}
    for x,y,u,v in lines:
        points = sorted({(a,b) for a,b,*_ in lines if min(x,u)<=a<=max(x,u)
                         and min(y,v)<=b<=max(y,v)}, reverse=(x,y)>(u,v))
        for start,end in zip(points,points[1:]):
            if (end,start) in result:
                del result[end,start]
            else:
                result[start,end] = None
    return [(*a,*b) for a,b in result]


def intersects(a,b,r,pad):
    """Slab test on a closed segment. Player movement inflates solid walls."""
    x,y=a
    dx,dy=b[0]-x,b[1]-y
    l,d,h,u=r
    start,end=0.,1.
    for t,delta,lo,hi in ((x,dx,l-pad,h+pad),(y,dy,d-pad,u+pad)):
        if not delta:
            if t < lo or t > hi:
                return False
            continue
        f,g=(lo-t)/delta,(hi-t)/delta
        if f>g:
            f,g=g,f
        if f>start:
            start=f
        if g<end:
            end=g
        if end<start:
            return False
    return True


class Arena:
    bounds=(-512,-336,512,336)

    def __init__(self, name='map01', *, blocks=None):
        self.name=name
        self.spawns, self.items = SPAWNS, ITEMS
        if name in ('map03','map04'):
            self.bounds = (-1152,-768,1152,768)
            self.spawns, self.items = YARD_STARTS, YARD_ITEMS
        if name == 'map04':
            self.spawns, self.items = HUB_STARTS, HUB_ITEMS
        self.blocks=MAPS[name] if blocks is None else blocks
        self.walls=edges(self.bounds)+perimeter(self.blocks)
        l,b,r,t=self.bounds
        self.points=[(x,y) for x in range(l+64,r-63,80) for y in range(b+56,t-55,80)
                     if self.clear((x,y),(x,y))]
        # Corner nodes keep straight corridors straight and detour only around solids.
        self.nodes=list(dict.fromkeys((x,y) for l,d,h,u in self.blocks
                        for x in (l-28,h+28) for y in (d-28,u+28)
                        if self.clear((x,y),(x,y))))
        self.paths={}
        # The visibility graph is shared by every start node and participant.
        neighbours = {p:self._links(p) for p in self.nodes}
        for src in self.nodes:
            todo=[(0.,src,[src])]
            while todo:
                length,node,path=heapq.heappop(todo)
                if (src,node) in self.paths:
                    continue
                self.paths[src,node]=(length,path)
                for nxt,cost in neighbours[node]:
                    if (src,nxt) not in self.paths:
                        heapq.heappush(todo,(length+cost,nxt,path+[nxt]))

    def visible(self,a,b):
        return not any(intersects(a,b,r,0) for r in self.blocks)

    def clear(self,a,b):
        l,d,r,t=self.bounds
        return (l+16<=a[0]<=r-16 and l+16<=b[0]<=r-16 and
                d+16<=a[1]<=t-16 and d+16<=b[1]<=t-16 and
                not any(intersects(a,b,r,15.99) for r in self.blocks))

    @lru_cache(1024)
    def _links(self,a):
        return [(p,math.dist(a,p)) for p in self.nodes if self.clear(a,p)]

    def route(self,a,b):
        if self.clear(a,b):
            return math.dist(a,b),[b]
        best,path=math.inf,[]
        ends = self._links(tuple(b))
        for n,d in self._links(tuple(a)):
            for m,e in ends:
                if (n,m) in self.paths:
                    f,via=self.paths[n,m]
                    if d+e+f<best:
                        best,path=d+e+f,via+[b]
        return best,path

    def distance(self,a,b):
        return self.route(a,b)[0]

    def build(self, path:Path, *, items=None, spawns=None):
        """UDMF map. Positive winding encloses solid holes."""
        data=['namespace = "zdoom";']
        def block(kind,**values):
            data.append(kind+' { '+' '.join(f'{k} = {v};' for k,v in values.items())+' }')
        alt=self.name=='map02'
        yard=self.name in ('map03','map04')
        # Keep the original lump order and geometry on historical maps.
        if self.name=='map04':
            vertices={}
            for x,y,u,v in self.walls:
                for point in ((x,y),(u,v)):
                    if point not in vertices:
                        vertices[point]=len(vertices)
                        block('vertex',x=float(point[0]),y=float(point[1]))
            for idx,(x,y,u,v) in enumerate(self.walls):
                side = 'W' if x+u<0 else 'E'
                tex = 'MT'+side+('SIDE' if abs(x-u)+abs(y-v)>128 else 'DOOR')
                if idx<4 or (min(abs(x),abs(u))>=464 and min(abs(y),abs(v))>=112
                             and x*y<0 and abs(x-u)+abs(y-v)>160):
                    tex='MTSTORE'
                block('sidedef',sector=0,texturemiddle='"'+tex+'"')
                a,b=vertices[x,y],vertices[u,v]
                block('linedef',v1=b if idx>=4 else a,v2=a if idx>=4 else b,
                      sidefront=idx,blocking='true')
        else:
            for i,r in enumerate([self.bounds,*self.blocks]):
                rect=edges(r)
                for x,y,*_ in rect:
                    block('vertex',x=float(x),y=float(y))
                for j in range(4):
                    idx=i*4+j
                    tex=('BRICK7' if alt else 'STONE2') if not i else (
                        ('METAL2','TEKWALL4','BROWN1','METAL3')[i%4])
                    if yard:
                        side = 'W' if r[0]+r[2]<0 else 'E'
                        short = (r[3]-r[1] <= r[2]-r[0]) == (j%2==0)
                        tex = 'MT'+side+('DOOR' if short else 'SIDE') if i else 'MTSTORE'
                    block('sidedef',sector=0,texturemiddle='"'+tex+'"')
                    a,b=idx,i*4+(j+1)%4
                    block('linedef',v1=b if i else a,v2=a if i else b,
                          sidefront=idx,blocking='true')
        block('sector',heightfloor=0,heightceiling=128,
              texturefloor='"MTDECK"' if yard else '"FLOOR4_8"' if alt else '"FLOOR0_1"',
              textureceiling='"F_SKY1"' if yard else '"CEIL3_5"',
              lightlevel=248 if yard else 208 if alt else 224)
        def thing(x,y,code,yaw=0):
            block('thing',x=float(x),y=float(y),type=code,angle=yaw,single='true',
                  coop='true',dm='true',**{f'skill{i}':'true' for i in range(1,6)})
        thing(-1056 if yard else -424,640 if yard else 0,1)
        for x,y,yaw in spawns or self.spawns:
            thing(x,y,11,yaw)
        for spec in self.items if items is None else items:
            thing(*spec)
        lumps=[(b'MAP01',b''),(b'TEXTMAP','\n'.join(data).encode('ascii')),(b'ENDMAP',b'')]
        if yard:
            from .yard_art import resources
            lumps.extend(resources())
        pack=struct.pack
        blob, directory = bytearray(), bytearray()
        for label,payload in lumps:
            directory.extend(pack('<II8s',12+len(blob),len(payload),label))
            blob.extend(payload)
        path.write_bytes(pack('<4sII',b'PWAD',len(lumps),12+len(blob))+blob+directory)

