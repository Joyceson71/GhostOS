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
    # Paint at 4x nominal geometry for clean outlines and transparent edges.
    n=size*4
    def pt(x,y):return (round(x*n/64),round(y*n/64))
    def polygon(draw,points,fill):draw.polygon([pt(*p) for p in points],fill=fill)
    def ellipse(draw,box,fill):draw.ellipse((*pt(*box[:2]),*pt(*box[2:])),fill=fill)
    wave=math.sin(index*math.tau/FRAMES)
    pulse=(1+math.cos(index*math.tau/FRAMES))/2
    base=Image.new("RGBA",(n,n))
    glow=Image.new("RGBA",(n,n));g=ImageDraw.Draw(glow)
    body=[(6,5),(32,17),(43,19),(51,28),(54,39),(52,46),(56,55+2*wave),
          (44,51-2*wave),(39,59),(30,51+2*wave),(23,57),(21,42),(14,35)]
    polygon(g,body,(128,59,255,round(110+75*pulse)))
    base.alpha_composite(glow.filter(ImageFilter.GaussianBlur(n/32)))
    art=Image.new("RGBA",(n,n));d=ImageDraw.Draw(art)
    polygon(d,body,(13,8,24,255))
    # The pointed hood is also the pointer. Only the lower shroud moves.
    polygon(d,[(8,7),(32,19),(43,21),(49,28),(51,38),(48,46),(51,52+2*wave),
          (43,48-2*wave),(38,54),(30,48+2*wave),(25,51),(24,39),(16,33)],(139,96,204,255))
    polygon(d,[(10,9),(31,21),(40,22),(46,28),(48,37),(44,43),(35,47),(27,44),(21,34)],(231,222,251,255))
    polygon(d,[(24,23),(31,24),(32,33),(28,37),(24,32)],(19,9,31,255))
    polygon(d,[(35,25),(43,23),(45,30),(40,36),(35,32)],(19,9,31,255))
    # Deep-set eyes and elongated screaming mouth.
    ellipse(d,(29,27,30.8,30.7),(239,74,111,round(180+75*pulse)))
    ellipse(d,(39,27,41,30.7),(239,74,111,round(180+75*pulse)))
    ellipse(d,(32,35,40,46),(22,10,35,255))
    polygon(d,[(34,37),(38,37),(37,40),(35,40)],(172,118,203,255))
    # Small trailing spectral embers, away from the click point.
    ellipse(d,(55,45+wave*3,57.5,47.5+wave*3),(166,105,255,round(80+120*pulse)))
    ellipse(d,(45,58-wave*2,47,60-wave*2),(187,155,255,round(60+100*(1-pulse))))
    base.alpha_composite(art)
    image=base.resize((size,size),Image.Resampling.LANCZOS)
    # Stable hotspot inside the solid hood, never in the animated tail.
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
    (dest/"index.theme").write_text("[Icon Theme]\nName=GhostOS-Apparition\nComment=Animated spectral apparition pointer\nInherits=Adwaita\n")
    data=encode()
    for alias in ALIASES:(dest/"cursors"/alias).write_bytes(data)

if __name__=="__main__":main()
