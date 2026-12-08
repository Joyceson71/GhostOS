#!/usr/bin/env python3
"""Build an original animated Xcursor; no timer or compositor plugin needed."""
from pathlib import Path
import math
import struct
from PIL import Image, ImageDraw, ImageFilter

ROOT=Path(__file__).resolve().parents[1]
SIZES=(24,32,48,64)
FRAMES=8
DELAY=110
ALIASES=("left_ptr","default","arrow","top_left_arrow")
TYPE=0xfffd0002

def frame(size,index):
    # Reuse the approved Celestial Phantom painting, isolating its hood and shroud.
    # Coordinates are relative to a 310x175 reference of the wallpaper.
    n=size*4
    wave=math.sin(index*math.tau/FRAMES)
    pulse=(1+math.cos(index*math.tau/FRAMES))/2
    art=Image.open(ROOT/"branding/wallpapers/concepts/celestial-phantom.png").convert("RGBA")
    art=art.resize((620,350),Image.Resampling.LANCZOS)
    mask=Image.new("L",art.size)
    d=ImageDraw.Draw(mask)
    outline=[(139,22),(147,23),(154,30),(157,42),(169,53),(177,68),
             (190,83),(184,93),(163,89),(155,107),(140,100),(128,110),
             (120,96),(100,100),(104,87),(87,85),(103,70),(116,56),
             (125,40),(131,28)]
    d.polygon([(x*2,y*2) for x,y in outline],fill=255)
    mask=mask.filter(ImageFilter.GaussianBlur(2.2))
    art.putalpha(mask)
    art=art.crop((170,40,384,224))
    # Keep the original painted folds and dimensional lighting.
    from PIL import ImageEnhance
    art=ImageEnhance.Brightness(art).enhance(1.22)
    alpha=art.getchannel("A")
    art=ImageEnhance.Contrast(art.convert("RGB")).enhance(1.12).convert("RGBA")
    art.putalpha(alpha)
    def pos(v):return round(v*n/64)
    body=art.resize((pos(48),pos(43+1.5*wave)),Image.Resampling.LANCZOS)
    base=Image.new("RGBA",(n,n))
    fog=Image.new("RGBA",(n,n));d=ImageDraw.Draw(fog)
    for j in range(5):
        x=28+j*5+3*math.sin(index*math.tau/FRAMES+j*.7)
        y=45+j*2.5
        d.ellipse((pos(x-8),pos(y-3),pos(x+8),pos(y+5)),fill=(120,92,211,round(35+35*pulse)))
    base.alpha_composite(fog.filter(ImageFilter.GaussianBlur(pos(3))))
    base.alpha_composite(body,(pos(13),pos(14)))
    # A separate high-contrast arrow is stationary throughout the animation.
    pointer=Image.new("RGBA",(n,n));d=ImageDraw.Draw(pointer)
    shape=[(5,5),(23,14),(15,16),(19,25),(15,27),(11,18),(6,24)]
    d.polygon([(pos(x),pos(y)) for x,y in shape],fill=(237,229,255,255),outline=(22,14,40,255),width=max(1,pos(1)))
    base.alpha_composite(pointer)
    image=base.resize((size,size),Image.Resampling.LANCZOS)
    hot=max(2,round(size*7/64))
    return image,hot,hot

def encode():
    chunks=[];toc=[]
    offset=16+12*len(SIZES)*FRAMES
    for size in SIZES:
        for i in range(FRAMES):
            image,x,y=frame(size,i)
            pixels=[]
            for r,g,b,a in image.getdata():
                pixels.append((a<<24)|((r*a+127)//255<<16)|((g*a+127)//255<<8)|((b*a+127)//255))
            chunk=struct.pack("<9I",36,TYPE,size,1,size,size,x,y,DELAY)+struct.pack(f"<{size*size}I",*pixels)
            toc.append(struct.pack("<3I",TYPE,size,offset));chunks.append(chunk);offset+=len(chunk)
    return struct.pack("<4I",0x72756358,16,0x10000,len(toc))+b"".join(toc+chunks)

def main():
    dest=ROOT/"branding/cursors/GhostOS-Apparition"
    (dest/"cursors").mkdir(parents=True,exist_ok=True)
    (dest/"index.theme").write_text("[Icon Theme]\nName=GhostOS-Apparition\nComment=Animated painted celestial apparition pointer\nInherits=Adwaita\n")
    data=encode()
    for alias in ALIASES:(dest/"cursors"/alias).write_bytes(data)

if __name__=="__main__":main()
