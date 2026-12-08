#!/usr/bin/env python3
"""Static logo, multi-size Xcursor and integration checks."""
from pathlib import Path
import configparser
import struct
from PIL import Image
root=Path(__file__).resolve().parents[1]
a=root/"iso/ghostos/airootfs"
brand=root/"branding/identity"
logo=brand/"logo.png"
with Image.open(logo) as im:
    assert im.mode=="RGBA" and im.size==(256,256)
    im.load()
    assert im.getpixel((0,0))[3]==0
    assert im.getpixel((128,100))[3]==255
for rel in ("branding/sddm/ghostos/logo.png","branding/plymouth/ghostos/logo.png","installer/calamares/branding/ghostos/logo.png","iso/ghostos/airootfs/usr/share/sddm/themes/ghostos/logo.png","iso/ghostos/airootfs/usr/share/plymouth/themes/ghostos/logo.png","iso/ghostos/airootfs/etc/calamares/branding/ghostos/logo.png"):
    assert (root/rel).read_bytes()==logo.read_bytes(),rel
assert (a/"usr/share/pixmaps/ghostos.svg").read_bytes()==(brand/"logo.svg").read_bytes()
assert (a/"usr/share/ghostos/branding/logo.txt").read_bytes()==(root/"config/fastfetch/ghostos.txt").read_bytes()
theme=root/"branding/cursors/GhostOS"
cfg=configparser.ConfigParser()
cfg.read(theme/"index.theme")
assert cfg["Icon Theme"]["Inherits"]=="Adwaita"
raw=(theme/"cursors/left_ptr").read_bytes()
magic,header,version,count=struct.unpack_from("<4I",raw)
assert (magic,header,version,count)==(0x72756358,16,0x10000,4)
end=header+count*12
for i,size in enumerate((24,32,48,64)):
    typ,sub,pos=struct.unpack_from("<3I",raw,header+12*i)
    assert typ==0xfffd0002 and sub==size and pos==end
    h,t,s,v,w,y,xh,yh,delay=struct.unpack_from("<9I",raw,pos)
    assert (h,t,s,v,w,y,delay)==(36,typ,size,1,size,size,0)
    assert 0<=xh<size and 0<=yh<size
    pixels=struct.unpack_from(f"<{size*size}I",raw,pos+h)
    assert pixels[yh*size+xh]>>24
    assert any(p==0 for p in pixels)
    assert all(max((p>>16)&255,(p>>8)&255,p&255)<=p>>24 for p in pixels)
    end=pos+h+size*size*4
assert end==len(raw)
for name in ("left_ptr","default","arrow","top_left_arrow"):
    assert (theme/"cursors"/name).read_bytes()==raw
for f in theme.rglob("*"):
    if f.is_file():
        assert (a/"usr/share/icons/GhostOS"/f.relative_to(theme)).read_bytes()==f.read_bytes()
assert 'enable_hyprcursor = false' in (root/"config/hypr/hyprland.lua").read_text()
assert 'XCURSOR_THEME' in (a/"usr/local/bin/ghostos-session").read_text()
assert 'CursorTheme=GhostOS' in (a/"etc/sddm.conf.d/ghostos.conf").read_text()
assert 'CursorTheme=GhostOS' in (root/"tools/ghost-install-finalize").read_text()
print("Ghost emblem PNG, SVG, text, four Xcursor sizes, hotspots, premultiplied pixels and asset mirrors verified; live rendering pending.")

# The desktop-only violet variant must keep the original cursor geometry and
# alpha channel, and must never overwrite the existing boot/login artwork.
phantom=root/"branding/cursors/GhostOS-Phantom"
variant=(phantom/"cursors/left_ptr").read_bytes()
assert len(variant)==len(raw) and variant!=raw
assert variant[:header+count*12]==raw[:header+count*12]
for i,size in enumerate((24,32,48,64)):
    _,_,pos=struct.unpack_from("<3I",raw,header+12*i)
    assert variant[pos:pos+36]==raw[pos:pos+36]
    for old,new in zip(struct.unpack_from(f"<{size*size}I",raw,pos+36),
                       struct.unpack_from(f"<{size*size}I",variant,pos+36)):
        assert old>>24==new>>24
        assert max((new>>16)&255,(new>>8)&255,new&255)<=new>>24
for name in ("left_ptr","default","arrow","top_left_arrow"):
    assert (phantom/"cursors"/name).read_bytes()==variant
for f in phantom.rglob("*"):
    if f.is_file():
        assert (a/"usr/share/icons/GhostOS-Phantom"/f.relative_to(phantom)).read_bytes()==f.read_bytes()
print("Phantom violet cursor: all sizes, hotspots, alpha and mirrors verified.")

# Real animated Xcursor frames with consistent hotspots and premultiplied ARGB.
import runpy
generator=runpy.run_path(str(root/"scripts/generate-apparition-cursor.py"))
animated=root/"branding/cursors/GhostOS-Apparition"
data=(animated/"cursors/left_ptr").read_bytes()
magic,header,version,count=struct.unpack_from("<4I",data)
assert (magic,header,version,count)==(0x72756358,16,0x10000,32)
end=header+12*count
for group,size in enumerate((24,32,48,64)):
    frames=[];hotspots=set()
    for index in range(8):
        typ,sub,pos=struct.unpack_from("<3I",data,header+12*(group*8+index))
        assert (typ,sub,pos)==(0xfffd0002,size,end)
        h,t,s,v,w,ht,x,y,delay=struct.unpack_from("<9I",data,pos)
        assert (h,t,s,v,w,ht,delay)==(36,typ,size,1,size,size,110)
        assert 0<=x<size and 0<=y<size
        hotspots.add((x,y))
        pixels=struct.unpack_from(f"<{size*size}I",data,pos+h)
        assert pixels[y*size+x]>>24>=200
        assert any(p==0 for p in pixels)
        assert all(max((p>>16)&255,(p>>8)&255,p&255)<=p>>24 for p in pixels)
        frames.append(pixels);end=pos+h+4*size*size
    assert len(hotspots)==1 and len(set(frames))>=6
    assert hotspots=={({24:3,32:4,48:4,64:5}[size],)*2}
assert end==len(data)
assert data==generator["encode"](), "Cursor must match ghost-only source sprites"
for alias in generator["ALIASES"]:
    assert (animated/"cursors"/alias).read_bytes()==data
for f in animated.rglob("*"):
    if f.is_file():assert (a/"usr/share/icons/GhostOS-Apparition"/f.relative_to(animated)).read_bytes()==f.read_bytes()
assert 'GhostOS-Apparition' in (a/"usr/local/bin/ghostos-session").read_text()
print("Apparition: 32 animated image chunks, four sizes, fixed hotspots and asset mirrors passed.")

# Every role has all four sizes, eight frames, a stable opaque hotspot,
# valid premultiplied pixels, and the exact generated aliases.
roles=generator["ROLES"]
names={name for aliases in roles.values() for name in aliases}
assert len(names)==sum(map(len,roles.values()))
assert names=={p.name for p in (animated/"cursors").iterdir()}
for role,aliases in roles.items():
    raw=generator["encode"](role)
    assert all((animated/"cursors"/name).read_bytes()==raw for name in aliases)
    assert struct.unpack_from("<4I",raw)==(0x72756358,16,0x10000,32)
    offset=400
    for group,size in enumerate(generator["SIZES"]):
        frames=[];hotspots=set()
        for i in range(8):
            typ,sub,pos=struct.unpack_from("<3I",raw,16+12*(group*8+i))
            assert (typ,sub,pos)==(0xfffd0002,size,offset)
            h,t,s,v,w,ht,x,y,delay=struct.unpack_from("<9I",raw,pos)
            assert (h,t,s,v,w,ht,delay)==(36,typ,size,1,size,size,110)
            assert 0<=x<size and 0<=y<size
            hotspots.add((x,y))
            pixels=struct.unpack_from(f"<{size*size}I",raw,pos+h)
            assert pixels[y*size+x]>>24>=200,(role,size,x,y)
            assert any(p==0 for p in pixels)
            assert all(max((p>>16)&255,(p>>8)&255,p&255)<=p>>24 for p in pixels)
            frames.append(pixels);offset=pos+h+4*size*size
        assert len(hotspots)==1 and len(set(frames))>=6,(role,size)
    assert offset==len(raw)
print(f"Complete apparition suite: {len(roles)} animated roles, {len(names)} names verified.")
