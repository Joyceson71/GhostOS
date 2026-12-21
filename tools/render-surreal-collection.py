"""Generate five distinct seamless procedural video environments."""
import numpy as np
import subprocess
from pathlib import Path
w,h=1366,768
y,x=np.mgrid[-1:1:complex(h),-w/h:w/h:complex(w)].astype(np.float32)
out=Path.home()/'.local/share/luna-wallpapers'
out.mkdir(parents=True,exist_ok=True)
for name in ('lost-dimension','silent-abyss','phantom-valley','fractured-reality','celestial-sanctuary'):
    dest=out/(name+'.mp4')
    tmp=out/(name+'.part.mp4')
    p=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{w}x{h}','-r','24','-i','-','-an','-c:v','libx264','-threads','2','-preset','veryfast','-crf','19','-pix_fmt','yuv420p',str(tmp)],stdin=subprocess.PIPE)
    for k in range(192):
        t=2*np.pi*k/192
        fog=(np.sin(x*4+y*7+t)+np.sin(x*9-y*4-t)+np.sin(x*17+y*12+2*t))/6+.5
        if name=='lost-dimension':
            z=1/(.18+np.abs(y+.12))
            grid=np.exp(-35*np.abs(np.sin(x*z*2.7+.1*np.sin(t))))+np.exp(-35*np.abs(np.sin(z*2)))
            light=grid*.22+fog*.12+np.exp(-5*(x*x+(y+.12)**2))*.22
            tint=(.66,.48,1)
        elif name=='silent-abyss':
            rays=np.maximum(0,np.cos(x*12/(y+2.1)+.4*np.sin(t)))**12
            light=np.exp(-(y+1)*1.8)*(.22+.32*rays)+fog*.12
            tint=(.18,.72,1)
        elif name=='phantom-valley':
            ridge=.18+.12*np.sin(x*4)+.08*np.sin(x*11)
            moon=np.clip((.25-np.hypot(x-.5,y+.42))*120,0,1)
            light=(.06+fog*.25+moon*.5)*(np.where(y>ridge,.16,1))
            tint=(.64,.58,.9)
        elif name=='fractured-reality':
            a=np.arctan2(y,x); r=np.hypot(x,y)
            cracks=np.exp(-24*np.abs(np.sin(a*7+r*9+.18*np.sin(t))))
            light=(cracks*.4+fog*.17)*np.exp(-r*.8)
            tint=(.8,.46,1)
        else:
            glow=np.exp(-2.5*(x*x+(y+.45)**2))
            pillars=np.exp(-25*np.abs(np.sin(x*5)))*np.clip(y+.4,0,1)
            light=glow*(.3+fog*.4)+pillars*.12
            tint=(1,.73,.38)
        rgb=np.stack([light*c for c in tint],axis=-1)
        p.stdin.write((np.clip(rgb,0,1)**.8*255).astype(np.uint8).tobytes())
    p.stdin.close()
    if p.wait(): raise SystemExit(name+' failed')
    tmp.replace(dest)
    print(name,flush=True)
