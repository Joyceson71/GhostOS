#!/usr/bin/env python3
"""Recolor the existing multi-size ghost Xcursor without changing its shape/hotspot."""
from pathlib import Path
import struct
root = Path(__file__).resolve().parents[1]
original = root/"branding/cursors/GhostOS/cursors/left_ptr"
dest = root/"branding/cursors/GhostOS-Phantom"
data=bytearray(original.read_bytes())
magic,header,version,count=struct.unpack_from("<4I",data)
assert magic==0x72756358 and count==4
for n in range(count):
    kind,size,pos=struct.unpack_from("<3I",data,header+n*12)
    h,t,s,v,w,ht,x,y,delay=struct.unpack_from("<9I",data,pos)
    assert kind==t==0xfffd0002 and w==ht==size
    for i in range(w*ht):
        off=pos+h+i*4
        p=struct.unpack_from("<I",data,off)[0]
        a=p>>24
        if not a: continue
        r,g,b=(p>>16)&255,(p>>8)&255,p&255
        # Cyan rim -> luminous violet, ivory body -> pale spectral lavender.
        if g>r+15*a/255 and b>r+15*a/255:
            rgb=(round(a*.72),round(a*.47),a)
        elif max(r,g,b)>a*.65:
            rgb=(round(a*.88),round(a*.82),a)
        else:
            rgb=(round(a*.07),round(a*.04),round(a*.14))
        struct.pack_into("<I",data,off,(a<<24)|(rgb[0]<<16)|(rgb[1]<<8)|rgb[2])
(dest/"cursors").mkdir(parents=True,exist_ok=True)
(dest/"index.theme").write_text("[Icon Theme]\nName=GhostOS-Phantom\nComment=Violet spectral pointer\nInherits=Adwaita\n")
for name in ("left_ptr","default","arrow","top_left_arrow"):
    (dest/"cursors"/name).write_bytes(data)
