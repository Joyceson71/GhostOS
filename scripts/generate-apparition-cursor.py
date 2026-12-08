#!/usr/bin/env python3
"""Build an original animated Xcursor; no timer or compositor plugin needed."""
from pathlib import Path
from functools import lru_cache
import struct
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
SIZES=(24,32,48,64)
FRAMES=8
DELAY=110
ALIASES=("left_ptr","default","arrow","top_left_arrow")
TYPE=0xfffd0002

@lru_cache(maxsize=1)
def artwork():
    # Eight extracted, aligned frames of the approved ghost-only concept.
    with Image.open(ROOT/"branding/cursor-art/spectral-sprites.png") as source:
        if source.size!=(384,48):raise ValueError("Unexpected spectral sprite sheet dimensions")
        return source.convert("RGBA")

def frame(size,index):
    if size not in SIZES or not 0<=index<FRAMES:raise ValueError("Invalid frame")
    image=artwork().crop((48*index,0,48*(index+1),48))
    image=image.resize((size,size),Image.Resampling.LANCZOS)
    # Remove tiny alpha residue from palette quantization and resampling.
    image.putalpha(image.getchannel("A").point(lambda a:0 if a<=8 else a))
    # The illuminated hood point is the hotspot. No arrow or other overlay.
    hot={24:3,32:4,48:4,64:5}[size]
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
    (dest/"index.theme").write_text("[Icon Theme]\nName=GhostOS-Apparition\nComment=Animated ghost-only spectral apparition pointer\nInherits=Adwaita\n")
    data=encode()
    for alias in ALIASES:(dest/"cursors"/alias).write_bytes(data)

if __name__=="__main__":main()
