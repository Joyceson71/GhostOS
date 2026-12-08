#!/usr/bin/env python3
"""Build an original animated Xcursor; no timer or compositor plugin needed."""
from pathlib import Path
from functools import lru_cache
import struct
import math
from PIL import Image, ImageDraw, ImageOps

ROOT=Path(__file__).resolve().parents[1]
SIZES=(24,32,48,64)
FRAMES=8
DELAY=110
ALIASES=("left_ptr","default","arrow","top_left_arrow")
TYPE=0xfffd0002
# Wayland cursor-shape names, X11 aliases and common toolkit compatibility names.
ROLES={
    "main": ALIASES+("left-arrow","right_ptr","top_right_arrow"),
    "link": ("pointer","hand2","pointing_hand","link","9d800788f1b08800ae810202380a0822"),
    "text": ("text","xterm","ibeam"),
    "vertical-text": ("vertical-text",),
    "busy": ("wait","watch","clock","0426c94ea35c87780ff01dc239897213"),
    "progress": ("progress","left_ptr_watch","half-busy","08e8e1c95fe2fc01f976f1e063a24ccd"),
    "grab": ("grab","hand1","openhand","5aca4d189052212118709018842178c0"),
    "grabbing": ("grabbing","closedhand","208530c400c041818281048008011002"),
    "move": ("move","all-scroll","all-resize","fleur","size_all","dnd-move","4498f0e0c1937ffe01fd06f973665830"),
    "cross": ("crosshair","cross","cross_reverse","diamond_cross","tcross","cell","plus","X_cursor","crosshair-cursor"),
    "horizontal": ("ew-resize","e-resize","w-resize","left_side","right_side","sb_h_double_arrow","h_double_arrow","size_hor","028006030e0e7ebffc7f7070c0600140"),
    "vertical": ("ns-resize","n-resize","s-resize","top_side","bottom_side","sb_v_double_arrow","v_double_arrow","size_ver","00008160000006810000408080010102"),
    "diagonal-down": ("nwse-resize","nw-resize","se-resize","top_left_corner","bottom_right_corner","bd_double_arrow","size_fdiag","c7088f0f3e6c8088236ef8e1e3e70000"),
    "diagonal-up": ("nesw-resize","ne-resize","sw-resize","top_right_corner","bottom_left_corner","fd_double_arrow","size_bdiag","fcf1c3c7cd4491d801f1e1c78f100000"),
    "column": ("col-resize","split_h"),
    "row": ("row-resize","split_v"),
    "blocked": ("not-allowed","no-drop","forbidden","crossed_circle","dnd-no-drop","03b6e0fcb3499374a867c041f52298f0"),
    "copy": ("copy","dnd-copy","1081e37283d90000800003c07f3ef6bf"),
    "alias": ("alias","dnd-link","3085a0e285430894940527032f8b26df"),
    "help": ("help","question_arrow","whats_this","d9ce0ab605698f320427677b458ad60b"),
    "menu": ("context-menu","dnd-ask"),
    "zoom-in": ("zoom-in",),
    "zoom-out": ("zoom-out",),
}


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

def role_frame(size,index,role):
    if role=="main":return frame(size,index)
    # Keep the same animated apparition. For precision roles the small spectral
    # glyph identifies the exact hotspot at the apparition hood.
    # All geometry is drawn at 4x a logical 48-pixel canvas.
    n=192;scale=4
    source=artwork().crop((index*48,0,(index+1)*48,48))
    colors={"link":(184,155,255),"busy":(156,116,255),"progress":(156,116,255),
            "blocked":(255,107,134),"copy":(153,235,184),"alias":(136,211,255)}
    color=colors.get(role,(223,202,255))
    alpha=source.getchannel("A")
    tint=ImageOps.colorize(ImageOps.grayscale(source.convert("RGB")),(9,3,20),color).convert("RGBA")
    tint=Image.blend(source,tint,.42 if role not in ("blocked","copy","alias") else .72)
    tint.putalpha(alpha)
    canvas=Image.new("RGBA",(n,n))
    canvas.alpha_composite(tint.resize((44*scale,44*scale),Image.Resampling.LANCZOS),(4*scale,4*scale))
    d=ImageDraw.Draw(canvas)
    dark=(15,5,30,255);light=(*color,255);x=y=12
    def line(points,width=2):
        coords=[(round(a*scale),round(b*scale)) for a,b in points]
        d.line(coords,fill=dark,width=(width+2)*scale,joint="curve")
        d.line(coords,fill=light,width=width*scale,joint="curve")
    def ring(r=6):
        box=tuple(round(v*scale) for v in (x-r,y-r,x+r,y+r))
        d.ellipse(box,outline=dark,width=4*scale)
        d.ellipse(box,outline=light,width=2*scale)
    def dot():
        d.ellipse(((x-1.5)*scale,(y-1.5)*scale,(x+1.5)*scale,(y+1.5)*scale),fill=light)
    def axis(dx,dy,ticks=True):
        line([(x-dx,y-dy),(x+dx,y+dy)])
        if ticks:
            # Blunt spectral end bars, not conventional arrowheads.
            tx,ty=-dy*.35,dx*.35
            for sign in (-1,1):
                a,b=x+sign*dx,y+sign*dy
                line([(a-tx,b-ty),(a+tx,b+ty)],1)
    if role in ("text","vertical-text"):
        if role=="text":
            line([(x,y-9),(x,y+9)]);line([(x-4,y-9),(x+4,y-9)]);line([(x-4,y+9),(x+4,y+9)])
        else:
            line([(x-9,y),(x+9,y)]);line([(x-9,y-4),(x-9,y+4)]);line([(x+9,y-4),(x+9,y+4)])
    elif role in ("busy","progress"):
        ring(8)
        angle=index*math.tau/FRAMES
        line([(x+8*math.cos(angle),y+8*math.sin(angle)),(x+11*math.cos(angle),y+11*math.sin(angle))],3)
        if role=="progress":line([(x-3,y),(x+3,y)],1)
    elif role=="horizontal":axis(9,0)
    elif role=="vertical":axis(0,9)
    elif role=="column":axis(8,0);line([(x,y-8),(x,y+8)],1)
    elif role=="row":axis(0,8);line([(x-8,y),(x+8,y)],1)
    elif role=="diagonal-down":axis(7,7)
    elif role=="diagonal-up":axis(7,-7)
    elif role=="move":axis(8,0);axis(0,8)
    elif role=="cross":axis(9,0,False);axis(0,9,False);ring(4)
    elif role=="blocked":ring(8);line([(x-5,y+5),(x+5,y-5)])
    elif role in ("zoom-in","zoom-out"):
        ring(7);line([(x+5,y+5),(x+10,y+10)]);line([(x-3,y),(x+3,y)],1)
        if role=="zoom-in":line([(x,y-3),(x,y+3)],1)
    elif role=="copy":
        line([(x-7,y-7),(x+4,y-7),(x+4,y+4),(x-7,y+4),(x-7,y-7)])
        line([(x-2,y-2),(x+9,y-2),(x+9,y+9),(x-2,y+9),(x-2,y-2)])
    elif role=="alias":ring(6);line([(x-8,y+6),(x+8,y-6)])
    elif role=="help":
        ring(8);line([(x-3,y-4),(x+3,y-4),(x+3,y-1),(x,y+2)],1)
        line([(x,y+5),(x,y+6)],1)
    elif role=="menu":
        for off in (-5,0,5):line([(x-6,y+off),(x+6,y+off)],1)
    elif role in ("grab","grabbing"):
        ring(8 if role=="grab" else 5)
        for dx,dy in ((-1,0),(1,0),(0,-1),(0,1)):
            line([(x+dx*8,y+dy*8),(x+dx*10,y+dy*10)],1)
    elif role=="link":ring(7)
    else:raise ValueError("Unknown cursor role: "+role)
    dot()
    image=canvas.resize((size,size),Image.Resampling.LANCZOS)
    image.putalpha(image.getchannel("A").point(lambda a:0 if a<=8 else a))
    hot=round(size*12/48)
    return image,hot,hot

def encode(role="main"):
    chunks=[];toc=[]
    offset=16+12*len(SIZES)*FRAMES
    for size in SIZES:
        for i in range(FRAMES):
            image,x,y=role_frame(size,i,role)
            pixels=[]
            for r,g,b,a in image.getdata():
                pixels.append((a<<24)|((r*a+127)//255<<16)|((g*a+127)//255<<8)|((b*a+127)//255))
            chunk=struct.pack("<9I",36,TYPE,size,1,size,size,x,y,DELAY)+struct.pack(f"<{size*size}I",*pixels)
            toc.append(struct.pack("<3I",TYPE,size,offset));chunks.append(chunk);offset+=len(chunk)
    return struct.pack("<4I",0x72756358,16,0x10000,len(toc))+b"".join(toc+chunks)

def main():
    dest=ROOT/"branding/cursors/GhostOS-Apparition"
    (dest/"cursors").mkdir(parents=True,exist_ok=True)
    (dest/"index.theme").write_text("[Icon Theme]\nName=GhostOS-Apparition\nComment=Complete animated spectral apparition cursor suite\nInherits=Adwaita\n")
    names=set()
    for role,aliases in ROLES.items():
        data=encode(role)
        for alias in aliases:
            if alias in names:raise ValueError("Duplicate alias: "+alias)
            names.add(alias)
            (dest/"cursors"/alias).write_bytes(data)


if __name__=="__main__":main()
