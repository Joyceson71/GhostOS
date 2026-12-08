#!/usr/bin/env python3
"""Render Holy Darkness's original static wallpaper and matching Waybar ornaments."""
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT=Path(__file__).resolve().parents[1]
W,H=1920,1080
rng=np.random.default_rng(721)
y,x=np.mgrid[0:H,0:W].astype(np.float32)
X=(x-W/2)/(W/2); Y=(y-H*.46)/(H*.65)
def glow(cx,cy,sx,sy):
    return np.exp(-((x-cx)/sx)**2-((y-cy)/sy)**2)
# Indigo dusk, a warm-white source, and restrained atmospheric grain.
base=np.zeros((H,W,3),np.float32)+[7,7,13]
base+=glow(960,455,660,530)[...,None]*[21,17,38]
base+=glow(960,350,185,300)[...,None]*[45,38,35]
base+=glow(960,690,460,160)[...,None]*[11,10,19]
base+=rng.normal(0,0.85,(H,W,1))
im=Image.fromarray(np.uint8(np.clip(base,0,255)),'RGB').convert('RGBA')
# Cathedral nave: layered Gothic arches, slender ribs and stone piers.
def arch(cx,top,shoulder,half,bottom):
    # Pointed arch with curved shoulders, sampled quadratic curves.
    pts=[(cx-half,bottom),(cx-half,shoulder)]
    for t in np.linspace(0,1,90):
        pts.append(((1-t)**2*(cx-half)+2*t*(1-t)*(cx-half)+t*t*cx,
                    (1-t)**2*shoulder+2*t*(1-t)*(top+50)+t*t*top))
    for t in np.linspace(0,1,90):
        pts.append(((1-t)**2*cx+2*t*(1-t)*(cx+half)+t*t*(cx+half),
                    (1-t)**2*top+2*t*(1-t)*(top+50)+t*t*shoulder))
    return pts+[(cx+half,bottom)]
d=ImageDraw.Draw(im,'RGBA')
for half,top,shoulder,c in [(870,-240,325,(6,6,12,240)),(700,-165,365,(11,10,19,225)),(515,-60,395,(15,13,25,225)),(345,53,430,(18,16,30,220)),(205,153,430,(32,28,48,210))]:
    pts=arch(960,top,shoulder,half,930)
    d.line(pts,fill=c,width=max(10,int(half*.065)),joint='curve')
    d.line(arch(960,top+9,shoulder,half-8,930),fill=(95,83,129,50),width=2)
# Narrow stained-glass tracery and distant floor.
for cx in [475,1445,280,1640]:
    half=39 if cx in (475,1445) else 24
    d.line(arch(cx,240 if half==39 else 135,420,half,760),fill=(110,96,144,46),width=3)
    d.line((cx,290,cx,755),fill=(125,106,157,36),width=2)
for i in range(8):
    yy=770+(i/7)**2*310
    d.line((0,yy,W,yy),fill=(118,105,154,15),width=2)
for xx in range(-1600,3600,240):
    d.line((960,720,xx,H),fill=(110,100,152,20),width=2)
# Subtle rays from the cross, no figures or occult symbols.
light=Image.new('RGBA',(W,H)); ld=ImageDraw.Draw(light)
for dx,a in [(-430,8),(-220,11),(-90,12),(90,12),(220,11),(430,8)]:
    ld.polygon([(953,335),(967,335),(960+dx+55,960),(960+dx-55,960)],fill=(229,219,255,a))
im=Image.alpha_composite(im,light.filter(ImageFilter.GaussianBlur(18)))
# Soft, layered mist on the floor, generated from low-frequency texture.
noise=Image.fromarray(rng.integers(0,255,(14,32),dtype=np.uint8)).resize((W,H),Image.Resampling.BICUBIC).filter(ImageFilter.GaussianBlur(18))
n=np.asarray(noise,dtype=np.float32)/255
fog=np.clip((n*.7+.15)*glow(960,785,820,115)*39,0,255).astype(np.uint8)
layer=Image.new('RGBA',(W,H),(153,140,183,0));layer.putalpha(Image.fromarray(fog))
im=Image.alpha_composite(im,layer)
# Cross: ivory light, understated bloom, proportional Latin cross.
cross=Image.new('RGBA',(W,H)); cd=ImageDraw.Draw(cross)
cd.rectangle((947,220,973,535),fill=(255,246,225,255))
cd.rectangle((858,305,1062,331),fill=(255,246,225,255))
for radius,opacity in [(60,.55),(24,.78),(8,.85)]:
    bloom=cross.filter(ImageFilter.GaussianBlur(radius));bloom.putalpha(bloom.getchannel('A').point(lambda a:round(a*opacity)))
    im=Image.alpha_composite(im,bloom)
im=Image.alpha_composite(im,cross)
d=ImageDraw.Draw(im,'RGBA')
for _ in range(130):
    px=int(rng.normal(960,330));py=int(rng.uniform(175,820))
    if 0<=px<W:
        a=int(rng.integers(10,65));d.ellipse((px,py,px+1,py+1),fill=(225,213,244,a))
# Restrained reflection, no text; a static PNG.
reflect=Image.new('RGBA',(W,H));rd=ImageDraw.Draw(reflect)
rd.polygon([(949,765),(971,765),(1005,1080),(915,1080)],fill=(229,217,243,27))
im=Image.alpha_composite(im,reflect.filter(ImageFilter.GaussianBlur(25)))
im.convert('RGB').save(ROOT/'branding/wallpapers/concepts/holy-darkness.png',optimize=True)
dest=ROOT/'config/waybar/identities'
# Matching small ivory cross framed by a pointed violet arch.
icon=Image.new('RGBA',(512,512));d=ImageDraw.Draw(icon)
d.line(arch(256,30,230,172,460),fill=(162,148,199,200),width=10,joint='curve')
d.rectangle((242,100,270,400),fill=(236,225,207,255))
d.rectangle((157,192,355,220),fill=(236,225,207,255))
icon.resize((128,128),Image.Resampling.LANCZOS).save(dest/'holy-darkness.png')
clock=Image.new('RGBA',(480,120));d=ImageDraw.Draw(clock)
d.line([(14,97),(14,28),(32,12),(448,12),(466,28),(466,97),(448,110),(32,110),(14,97)],fill=(180,165,214,115),width=2)
d.line((40,103,440,103),fill=(231,218,196,65),width=1)
clock.save(dest/'holy-darkness-clock.png')
