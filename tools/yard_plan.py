"""Draw a scale plan from the arena definition. Uses Windows system fonts."""
import argparse
from math import cos, sin, radians
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

from mindtrace.arena import Arena

S = 3
ink, blue, grey = '#192f50', '#2564e9', '#5d718a'


def draw_plan(name):
    a = Arena(name)
    hub = name=='map04'
    out = Path('docs/verification') / ('hub-plan.png' if hub else 'yard-plan.png')
    im = Image.new('RGB', (1280*S, 1056*S), '#ffffff')
    d = ImageDraw.Draw(im)

    def scaled(t):
        return tuple(round(v*S) for v in t)

    def txt(x, y, label, size=16, color=ink, bold=False, anchor='mm', latin=False):
        name = ('segoeuib.ttf' if bold else 'segoeui.ttf') if latin else ('msyhbd.ttc' if bold else 'msyh.ttc')
        face = ImageFont.truetype('C:/Windows/Fonts/'+name, size*S)
        d.text(scaled((x,y)), label, color, face, anchor=anchor)

    def box(c, color, border=None, width=1):
        d.rectangle(scaled(c), fill=color, outline=border, width=width*S)

    def circle(x,y,r,color,edge=None):
        d.ellipse(scaled((x-r,y-r,x+r,y+r)), fill=color, outline=edge, width=2*S)

    def line(c, color, width=1):
        d.line(scaled(c),fill=color,width=width*S)

    def pos(x,y):
        return 640+x/2, 506-y/2

    txt(64,34,'MINDTRACE    /    MAP '+name[-2:],17,blue,True,'lm',True)
    txt(64,79,'北环 · 转运枢纽' if hub else '北环货运站',34,ink,True,'lm')
    txt(1216,42,'2304 × 1536',27,ink,True,'rm',True)
    txt(1216,81,'个人赛    /    初始物资与出生点',17,grey,False,'rm')
    box((64,122,1216,890),'#f2f6fb')
    for i in range(-8,9):
        x=640+i*64
        line((x,123,x,889),'#dfe7f2')
    for i in range(-5,6):
        y=506+i*64
        line((65,y,1215,y),'#dfe7f2')
    for i,(l,b,r,t) in enumerate(a.blocks):
        x,y=pos(l,t)
        u,v=pos(r,b)
        warm=l+r<0
        dark,mid,lit=('#98502e','#c97444','#e99259') if warm else ('#27557b','#427caa','#6599c4')
        box((x+3,y+5,u+3,v+5),'#ced8e3')
        box((x,y,u,v),mid,dark,2)
        horiz=u-x>v-y
        for k in range(8,int(u-x if horiz else v-y)-5,7):
            line((x+k,y+4,x+k,v-4) if horiz else (x+4,y+k,u-4,y+k),lit,2)
        box((x+2,y+2,u-2,y+4),lit)
        box((x+2,v-5,u-2,v-2),dark)
    box((63,121,1217,891),None,ink,3)
    def spawn(x,y,angle):
        circle(x,y,16,'white',blue)
        d.polygon([scaled((x+r*cos(radians(angle+off)),y-r*sin(radians(angle+off)))) for r,off in [(12,0),(10,139),(5,180),(10,-139)]],fill=blue)
    for x,y,angle in a.spawns:
        spawn(*pos(x,y),angle)

    def item(x,y,k):
        if k in (2012,2011):
            circle(x,y,13 if k==2012 else 10,'#068666','white')
            w=7 if k==2012 else 5
            line((x-w,y,x+w,y),'white',4)
            line((x,y-w,x,y+w),'white',4)
        elif k==2018:
            d.polygon([scaled((x+u,y+v)) for u,v in [(0,-13),(12,-9),(10,6),(0,14),(-10,6),(-12,-9)]],fill='#845ac4')
            txt(x,y,'A',14,'white',True,latin=True)
        elif k in (2001,2002,2003):
            circle(x,y,16 if k==2003 else 14,'#e2364b' if k==2003 else ink,'white')
            txt(x,y,{2001:'S',2002:'C',2003:'R'}[k],17,'white',True,latin=True)
        else:
            box((x-7,y-7,x+7,y+7),'#f0ae27','#be780c')
            for u in (-3,0,3):
                line((x+u,y-4,x+u,y+4),'#785117')
    for x,y,k in a.items:
        item(*pos(x,y),k)
    spawn(80,938,45)
    txt(107,938,'出生点 × 8',17,ink,True,'lm')
    for x,k,label in [(262,2001,'霰弹枪'),(423,2002,'机枪'),(562,2003,'火箭筒'),(737,2012,'医疗补给'),(933,2018,'护甲'),(1105,2007,'弹药')]:
        item(x,938,k)
        txt(x+25,938,label,17,ink,True,'lm')
    line((64,981,1216,981),'#dee6ef')
    txt(64,1013,'北 ↑     /     两色均为实体掩体，按实际尺寸绘制',15,grey,False,'lm')
    txt(1065,1013,'256',15,ink,True,'rm',True)
    line((1088,1013,1216,1013),ink,2)
    for x in (1088,1216):
        line((x,1007,x,1019),ink,2)
    im.resize((1280,1056),Image.Resampling.LANCZOS).save(out)


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('name',choices=['map03','map04'],nargs='?',default='map03')
    draw_plan(parser.parse_args().name)
