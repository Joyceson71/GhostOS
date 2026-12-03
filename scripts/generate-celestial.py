#!/usr/bin/env python3
"""Original deterministic celestial artwork, without baked-in interface controls."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter
import math, random
root=Path(__file__).resolve().parents[1]
grub=root/'branding/grub/obsidian'
w,h=960,540
im=Image.new('RGB',(w,h))
p=im.load()
for y in range(h):
    v=y/h
    for x in range(w):
        u=x/w
        a=math.exp(-((u-.08-.09*math.sin(v*5))**2/.012+(v-.24)**2/.12))
        b=math.exp(-((u-.92+.07*math.sin(v*6))**2/.014+(v-.35)**2/.15))
        c=math.exp(-((u-.5)**2/.055+(v-.86)**2/.004))
        noise=(1+math.sin(x*.047+y*.079+3*math.sin(y*.035)))*.5
        p[x,y]=tuple(round(base+A*a*(.45+.55*noise)+B*b*(.45+.55*noise)+C*c) for base,A,B,C in ((5,13,55,19),(9,48,25,49),(24,100,108,91)))
d=ImageDraw.Draw(im)
rng=random.Random(421)
for _ in range(180):
    x,y=rng.randrange(w),rng.randrange(10,430)
    if 280<x<680 and 100<y<390: continue
    q=rng.randrange(65,180)
    d.point((x,y),fill=(q//2,q*3//4,q))
for layer in range(3):
    points=[(0,h)]
    for x in range(0,w+1,8):
        y= int(440+layer*29+20*math.sin(x*.014+layer*2)+13*math.sin(x*.037+layer)+10*math.sin(x*.071))
        points.append((x,y))
    points.extend([(w,h)])
    d.polygon(points,fill=((12,24,49),(8,17,36),(5,11,25))[layer])
im.quantize(colors=256).save(grub/'background.png',bits=8,optimize=True)
im.save(root/'branding/sddm/ghostos/celestial.png',optimize=True)
# Preserve original logo as canonical identity. A separate transparent halo
# combines the existing ghost shape with an orbital crescent and soft glow.
n=256
halo=Image.new('RGBA',(n,n)); d=ImageDraw.Draw(halo)
d.arc((20,15,220,215),108,302,fill=(94,195,255,255),width=5)
d.arc((26,21,214,209),112,267,fill=(154,125,255,200),width=2)
d.polygon([(198,12),(201,24),(213,27),(201,30),(198,42),(195,30),(183,27),(195,24)],fill=(218,244,255,255))
ghost=Image.open(root/'branding/identity/logo.png').convert('RGBA')
# Strip only the known dark plate, retaining the white silhouette and eyes.
pix=ghost.load()
for y in range(n):
    for x in range(n):
        r,g,b,a=pix[x,y]
        if (r,g,b)==(11,18,32): pix[x,y]=(0,0,0,0)
ghost=ghost.resize((154,154),Image.Resampling.LANCZOS)
halo.alpha_composite(ghost,(59,54))
glow=halo.filter(ImageFilter.GaussianBlur(8))
glow.alpha_composite(halo)
for target in (grub,root/'branding/sddm/ghostos',root/'branding/plymouth/ghostos'):
    glow.save(target/'celestial-emblem.png',optimize=True)
for name in ('nw','n','ne','w','c','e','sw','s','se'):
    side='w' in name or 'e' in name
    for prefix,ww,hh,bg,edge in [('panel',10 if side else 2,8 if 'n' in name or 's' in name else 2,(10,17,37,255),(75,107,160,255)),('select',12 if side else 2,2,(32,49,89,255),(112,211,246,255))]:
        tile=Image.new('RGBA',(ww,hh),bg); draw=ImageDraw.Draw(tile)
        if 'n' in name: draw.line((0,0,ww-1,0),fill=edge)
        if 's' in name: draw.line((0,hh-1,ww-1,hh-1),fill=(134,110,211,255))
        if 'w' in name: draw.line((0,0,0,hh-1),fill=edge,width=min(3,ww))
        if 'e' in name: draw.line((ww-1,0,ww-1,hh-1),fill=(134,110,211,255))
        tile.save(grub/f'{prefix}_{name}.png')
im.resize((640,480)).save(root/'iso/ghostos/syslinux/splash.png')
