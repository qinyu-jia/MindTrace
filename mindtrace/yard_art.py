"""Original painted steel, concrete and skyline for the freight yard.

Everything is generated once at WAD creation, outside the simulation loop.
No system fonts, external art, gameplay randomness or network requests.
"""
from io import BytesIO
from random import Random

import numpy as np
from PIL import Image, ImageDraw, ImageFont

WHITE = '#f4edd8'
STEEL = '#263743'
AMBER = '#ffc344'


def png(im, grain=0):
    if grain:
        rng = np.random.default_rng(300)
        pixels = np.asarray(im, dtype=np.int16)
        noise = rng.integers(-grain, grain+1, (*pixels.shape[:2], 1))
        im = Image.fromarray((pixels + noise).clip(0, 255).astype('uint8'))
    out = BytesIO()
    im.save(out, format='PNG')
    return out.getvalue()


def hazard(d, x, y, length):
    d.rectangle((x,y,x+length-1,y+7), STEEL)
    for i in range(x, x+length-11, 12):
        d.polygon([(i,y+7),(i+5,y+7),(i+11,y),(i+6,y)], AMBER)


def container(west, door):
    w = 128 if door else 256
    base, light, dark = (('#ba5026','#ed8947','#7e301c') if west else
                         ('#28608a','#4b9ebe','#153951'))
    im = Image.new('RGB',(w,128), base)
    d = ImageDraw.Draw(im)
    for x in range(6,w-6,12):
        d.rectangle((x,7,x+6,119), dark)
        d.line((x+7,7,x+7,119), light, 2)
    for y in (0,119):
        d.rectangle((0,y,w-1,y+8),dark)
        d.line((0,y+1,w-1,y+1),light)
        for x in (0,w-12):
            d.rectangle((x,y,x+11,y+8),STEEL)
            d.rectangle((x+3,y+2,x+8,y+5),'#171e26')
    if door:
        d.line((63,0,63,127),STEEL,4)
        for x in (10,51,75,116):
            d.rectangle((x,6,x+3,120),STEEL)
            d.line((x+1,8,x+1,119),'#c5c5b4',2)
            for y in (18,65,99):
                d.rectangle((x-2,y,x+5,y+3),'#848986')
            d.rectangle((x-4,79,x+7,82),WHITE)
        hazard(d,19,93,28)
        d.rectangle((84,28,109,54),dark)
        d.text((87,30),'03',WHITE,font=ImageFont.load_default(size=17))
    else:
        for x in (18,36):
            d.polygon([(x,68),(x+10,45),(x+23,45),(x+13,68)],WHITE)
        d.text((65,39),'NORTH',WHITE,font=ImageFont.load_default(size=30),stroke_width=1)
        d.text((66,74),'F R E I G H T   /   0 3',WHITE,font=ImageFont.load_default(size=10))
        hazard(d,12,102,48)
        d.rectangle((198,12,248,37),dark)
        d.text((201,16),'MT  0319',WHITE,font=ImageFont.load_default(size=10))
        d.text((201,26),'22G1',WHITE,font=ImageFont.load_default(size=9))
        for x in range(6,w-6,12):
            d.line((x,43,x,86),dark)
    return png(im,9)


def warehouse():
    im = Image.new('RGB',(512,128),'#888e8b')
    d = ImageDraw.Draw(im)
    for y in range(0,128,16):
        d.line((0,y,511,y),'#555e60',2)
        for x in range((y//16%2)*32,512,64):
            d.line((x,y,x,y+16),'#596266',2)
    d.rectangle((0,0,511,11),STEEL)
    d.rectangle((0,119,511,127),STEEL)
    for x in range(8,512,32):
        d.rectangle((x,15,x+27,34),'#384d58')
        d.rectangle((x+2,17,x+25,24),'#94bbc2')
        d.line((x+14,16,x+14,33),STEEL,2)
    for x in (0,216,480):
        d.rectangle((x,0,x+12,127),STEEL)
        d.line((x+2,0,x+2,127),'#acb2af',2)
    d.rectangle((240,39,454,127),STEEL)
    for y in range(45,127,6):
        d.rectangle((247,y,447,y+3),'#707b81')
    hazard(d,246,39,204)
    d.rectangle((41,43,186,100),'#19384b')
    d.text((51,54),'DEPOT',WHITE,font=ImageFont.load_default(size=25))
    d.text((142,54),'03',AMBER,font=ImageFont.load_default(size=25))
    d.line((52,88,175,88),AMBER,3)
    return png(im,8)


def pavement():
    im = Image.new('RGB',(256,256),'#858483')
    d = ImageDraw.Draw(im)
    for i in (0,128):
        d.line((i,0,i,255),'#585b5c')
        d.line((0,i,255,i),'#585b5c')
    d.line((63,0,63,255),'#e6b440',5)
    for i in range(0,256,32):
        d.line((74,i,74,i+15),'#ddd7c2',2)
    return png(im,12)


def skyline():
    im = Image.new('RGB',(1024,256))
    d = ImageDraw.Draw(im)
    for y in range(256):
        t = min(1, y/100)
        d.line((0,y,1023,y),(int(39+186*t),int(103+122*t),int(173+43*t)))
    rng = Random(723)
    for _ in range(66):
        x,y = rng.randrange(1024),rng.randrange(32,82)
        d.ellipse((x-27,y,x+30,y+3),'#d4e3e5')
    for x in range(0,1024,20):
        d.rectangle((x,rng.randint(79,96),x+22,128),'#657e90')
    for x in (92,373,695,925):
        color='#485c68'
        d.line((x,112,x,44),color,5)
        d.line((x-23,57,x+69,57),color,4)
        d.line((x-22,57,x,44,x+60,57),color,1)
        d.line((x+48,57,x+48,76),color)
        d.rectangle((x-7,57,x+7,63),color)
        d.rectangle((x-1,42,x+1,44),'#ff8049')
    # The renderer samples rows ~125..200 near the camera horizon.
    return png(Image.fromarray(np.roll(np.asarray(im), 102, axis=0)))


def resources():
    yield b'ZMAPINFO', b'map MAP01 "North Freight" { sky1 = "MTSKY", 0.0 }'
    yield b'TX_START', b''
    yield b'MTSKY', skyline()
    yield b'MTSTORE', warehouse()
    yield b'MTDECK', pavement()
    for side in ('W','E'):
        for face in ('SIDE','DOOR'):
            yield ('MT'+side+face).encode(), container(side=='W', face=='DOOR')
    yield b'TX_END', b''

