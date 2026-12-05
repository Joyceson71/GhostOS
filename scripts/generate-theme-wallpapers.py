#!/usr/bin/env python3
"""Original procedural gothic illustrations; no downloaded art or fonts."""
import json
import math
import random
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "branding/wallpapers"
THEMES = json.loads((ROOT/"config/ghostos/themes.json").read_text())
W,H = 960,540
EXTRA = ("forgotten-graves","the-visitor","black-chapel","hollow-woods",
         "midnight-manor","spectral-lake","abandoned-crypt","the-last-lantern")
SCENES = ("cemetery","specter","chapel","forest","manor","lake","crypt","lantern")
PALETTES = [(95,71,145),(112,37,54),(49,94,107),(89,101,83),
            (128,91,64),(69,79,128),(104,72,104),(85,99,112)]

def mix(a,b,t):
    return tuple(round(x+(y-x)*t) for x,y in zip(a,b))

def silhouette(draw,x,y,height,color,rng,branches=True):
    width=max(2,height//22)
    pts=[(x,y),(x+rng.randint(-12,12),y-height//2),(x+rng.randint(-18,18),y-height)]
    draw.line(pts,fill=color,width=width)
    if branches:
        def branch(x,y,length,angle,depth):
            xx=x+math.cos(angle)*length; yy=y+math.sin(angle)*length
            draw.line((x,y,xx,yy),fill=color,width=max(1,int(length/12)))
            if depth:
                branch(xx,yy,length*.67,angle-rng.uniform(.2,.65),depth-1)
                branch(xx,yy,length*.65,angle+rng.uniform(.25,.72),depth-1)
        for j in range(5):
            branch(x,y-height*(.40+j*.095),height*rng.uniform(.21,.38),
                   -math.pi/2+(-1 if j%2 else 1)*rng.uniform(.5,1.2),2)

def grave(draw,x,y,s,c):
    w=s*.47
    draw.rounded_rectangle((x-w,y-s,x+w,y),radius=max(2,int(w*.38)),fill=c)
    draw.rectangle((x-w*1.3,y-3,x+w*1.3,y+5),fill=c)
    if s>37:
        draw.line((x,y-s*.80,x,y-s*.44),fill=mix(c,(95,91,109),.55),width=2)
        draw.line((x-w*.4,y-s*.67,x+w*.4,y-s*.67),fill=mix(c,(95,91,109),.55),width=2)

def ghost(layer,x,y,s,accent,hood=False):
    d=ImageDraw.Draw(layer)
    # Wavy hem, tapered mantle, and empty eye sockets.
    color=(*mix(accent,(203,212,225),.64),176)
    d.ellipse((x-s*.32,y-s*.98,x+s*.32,y-s*.35),fill=color)
    d.polygon([(x-s*.32,y-s*.64),(x-s*.53,y-s*.12),(x-s*.28,y-s*.23),
               (x-s*.10,y+s*.04),(x+s*.09,y-s*.20),(x+s*.35,y-s*.02),
               (x+s*.46,y-s*.20),(x+s*.32,y-s*.64)],fill=color)
    if hood:
        d.ellipse((x-s*.23,y-s*.83,x+s*.23,y-s*.38),fill=(10,9,18,230))
    for eye in (-1,1):
        cx=x+eye*s*.115
        d.ellipse((cx-s*.042,y-s*.67,cx+s*.042,y-s*.58),fill=(12,9,20,235) if not hood else (212,198,240,230))
    return layer

def building(d,x,y,s,c,accent,chapel=False):
    w=s*.75; h=s*.63
    d.rectangle((x-w,y-h,x+w,y),fill=c)
    d.polygon([(x-w*1.16,y-h),(x,y-h-s*.44),(x+w*1.16,y-h)],fill=c)
    if chapel:
        d.rectangle((x-s*.18,y-s*1.3,x+s*.18,y),fill=c)
        d.polygon([(x-s*.25,y-s*1.3),(x,y-s*1.86),(x+s*.25,y-s*1.3)],fill=c)
        d.line((x,y-s*1.98,x,y-s*1.72),fill=c,width=3)
        d.line((x-s*.09,y-s*1.9,x+s*.09,y-s*1.9),fill=c,width=3)
    for j in (-1,0,1):
        cx=x+j*s*.43
        d.rounded_rectangle((cx-s*.068,y-h*.73,cx+s*.068,y-h*.28),radius=6,fill=mix(c,accent,.53))
        d.line((cx,y-h*.73,cx,y-h*.28),fill=c,width=2)
    d.rounded_rectangle((x-s*.12,y-s*.35,x+s*.12,y),radius=9,fill=(6,5,12))

def draw_scene(index,scene,accent):
    rng=random.Random(7320+index*997)
    sky=(9,8,16); horizon=mix(sky,accent,.56)
    img=Image.new("RGB",(W,H))
    d=ImageDraw.Draw(img)
    moon_x=rng.randint(560,815); moon_y=rng.randint(90,168)
    for y in range(H):
        t=y/(H-1)
        d.line((0,y,W,y),fill=mix(sky,horizon,math.sin(t*math.pi)*.9))
    # Diffuse moonlight and soft streaks of low cloud.
    glow=Image.new("RGBA",(W,H)); gd=ImageDraw.Draw(glow)
    r=rng.randint(40,67)
    gd.ellipse((moon_x-r*2.4,moon_y-r*2.4,moon_x+r*2.4,moon_y+r*2.4),fill=(*accent,105))
    glow=glow.filter(ImageFilter.GaussianBlur(45))
    img=Image.alpha_composite(img.convert("RGBA"),glow)
    d=ImageDraw.Draw(img)
    moon=mix(accent,(215,209,229),.74)
    d.ellipse((moon_x-r,moon_y-r,moon_x+r,moon_y+r),fill=moon)
    for _ in range(17):
        x=moon_x+rng.uniform(-r*.65,r*.65); y=moon_y+rng.uniform(-r*.65,r*.65)
        cr=rng.randint(2,8)
        if math.hypot(x-moon_x,y-moon_y)+cr<r:
            d.ellipse((x-cr,y-cr,x+cr,y+cr),fill=mix(moon,accent,.18))
    if index%5==1:
        d.ellipse((moon_x-r*.32,moon_y-r*1.1,moon_x+r*1.34,moon_y+r*.91),fill=mix(sky,horizon,.6))
    for j in range(2):
        hill=mix(sky,horizon,.67-j*.26)
        pts=[(0,H)]
        for x in range(0,W+1,30):
            y=H*(.62+j*.085)+math.sin(x/115+index+j)*23+rng.randint(-10,10)
            pts.append((x,y))
        d.polygon(pts+[(W,H)],fill=hill)
    for _ in range(22):
        x=rng.randrange(W); h=rng.randrange(32,105); y=rng.randrange(355,410)
        silhouette(d,x,y,h,mix(sky,horizon,.42),rng,branches=False)
    fog=Image.new("RGBA",(W,H)); fd=ImageDraw.Draw(fog)
    for _ in range(18):
        x=rng.randint(-160,W); y=rng.randint(260,455)
        fd.ellipse((x,y,x+rng.randint(140,430),y+rng.randint(9,45)),fill=(*mix(accent,(145,153,170),.5),rng.randint(12,36)))
    img=Image.alpha_composite(img,fog.filter(ImageFilter.GaussianBlur(15)))
    d=ImageDraw.Draw(img)
    ground=(8,8,14)
    d.polygon([(0,427),(200,397),(370,424),(580,411),(760,399),(960,423),(960,H),(0,H)],fill=ground)
    subject=moon_x+rng.randint(-75,55)
    if scene in ("cemetery","crypt","chapel"):
        for i in range(22):
            x=rng.randrange(90,W-60); y=rng.randrange(416,560)
            grave(d,x,y,int((y-350)*rng.uniform(.27,.52)),mix(ground,accent,rng.uniform(.08,.24)))
        if scene=="chapel":
            building(d,subject,420,117,(12,10,20),accent,True)
        if scene=="crypt":
            d.rectangle((subject-90,300,subject+90,444),fill=(15,13,22))
            d.polygon([(subject-106,305),(subject,246),(subject+106,305)],fill=(15,13,22))
            d.rounded_rectangle((subject-38,325,subject+38,444),radius=35,fill=(4,4,9))
            for x in (subject-74,subject+68):
                d.rectangle((x,313,x+9,444),fill=mix(ground,accent,.28))
    elif scene=="manor":
        building(d,subject,423,150,(12,10,18),accent)
        building(d,subject-104,430,79,(10,9,16),accent)
        for x in range(75,910,32):
            d.line((x,470,x,501),fill=(17,15,26),width=3)
        d.line((75,481,910,481),fill=(17,15,26),width=3)
    elif scene=="lake":
        d.rectangle((0,415,W,H),fill=mix(ground,accent,.16))
        for _ in range(75):
            yy=rng.randint(418,539); xx=int(rng.gauss(moon_x,80)); length=rng.randint(6,100)
            d.line((xx,yy,xx+length,yy),fill=mix(ground,moon,rng.uniform(.06,.29)),width=1)
    elif scene=="forest":
        for x in range(35,W,75):
            if abs(x-subject)>70:
                silhouette(d,x,490,rng.randint(100,260),mix(ground,accent,.08),rng)
    elif scene=="lantern":
        d.line((subject-70,445,subject-70,237,subject-18,237),fill=(11,9,17),width=7)
        d.rectangle((subject-38,249,subject+4,306),fill=(18,13,19))
        d.rectangle((subject-32,255,subject-2,299),fill=(183,125,69))
        d.line((subject-17,251,subject-17,302),fill=(20,13,17),width=3)
    # Apparitions: restrained secondary shapes, dominant figure in spectral scenes.
    spirits=Image.new("RGBA",(W,H))
    s=145 if scene=="specter" else (103 if scene in ("lake","forest","lantern") else 66)
    ghost(spirits,subject,435,s,accent,hood=(index%3==0))
    if index%4==2:
        ghost(spirits,subject-180,399,s*.55,accent)
    img=Image.alpha_composite(img,spirits.filter(ImageFilter.GaussianBlur(12)))
    img=Image.alpha_composite(img,spirits.filter(ImageFilter.GaussianBlur(.65)))
    d=ImageDraw.Draw(img)
    for x in (rng.randint(-20,95),rng.randint(870,980)):
        silhouette(d,x,550,rng.randint(245,440),(5,5,10),rng)
    for _ in range(110):
        x=rng.randint(0,W); y=rng.randint(508,H); h=rng.randint(4,20)
        d.line((x,y,x+rng.randint(-5,5),y-h),fill=(5,5,10),width=1)
    # Vignette leaves workspace content legible and keeps the scene nocturnal.
    shade=Image.new("L",(W,H))
    shade.putdata([int(min(105, max(0,((x-W*.52)/(W*.67))**2+((y-H*.46)/(H*.77))**2)*57)) for y in range(H) for x in range(W)])
    img=Image.composite(Image.new("RGB",(W,H),(4,3,8)),img.convert("RGB"),shade)
    return img.resize((1920,1080),Image.Resampling.LANCZOS)

def main():
    (OUT/"themes").mkdir(parents=True,exist_ok=True)
    (OUT/"haunted").mkdir(parents=True,exist_ok=True)
    for i,(name,palette) in enumerate(THEMES.items()):
        accent=tuple(bytes.fromhex(palette["accent"].lstrip("#")))
        # Theme colors tint the lighting, not the dark background.
        accent=mix(PALETTES[i%8],accent,.35)
        scene=SCENES[i%8]
        p=OUT/"themes"/(name+".png")
        draw_scene(i,scene,accent).save(p,optimize=True)
        print(name,scene,flush=True)
    for j,name in enumerate(EXTRA):
        p=OUT/"haunted"/(name+".png")
        draw_scene(j+16,SCENES[j],PALETTES[j]).save(p,optimize=True)
        print(name,flush=True)
    (OUT/"phantom.png").write_bytes((OUT/"themes/phantom.png").read_bytes())

if __name__=="__main__":
    main()
