"""Render a seamless procedural cosmic accretion scene as H.264."""
import numpy as np
import subprocess,sys
w,h=1366,768
y,x=np.mgrid[-1:1:complex(h),-w/h:w/h:complex(w)].astype(np.float32)
rng=np.random.default_rng(71)
stars=np.zeros((h,w),np.float32)
for _ in range(1800):
    j,i=rng.integers(0,h),rng.integers(0,w)
    stars[j,i]=rng.uniform(.08,.85)**2
r=np.hypot(x,y)
d=np.hypot(x,y*3.5)
a=np.arctan2(y*3.5,x)
base=np.exp(-((d-.66)/.28)**2)
halo=np.exp(-((r-.38)/.035)**2)
mask=np.clip((r-.32)*90,0,1)
p=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{w}x{h}','-r','24','-i','-','-an','-c:v','libx264','-preset','fast','-crf','19','-pix_fmt','yuv420p',sys.argv[1]],stdin=subprocess.PIPE)
for k in range(192):
    t=2*np.pi*k/192
    turbulence=.55+.24*np.sin(12*a-18*d+t)+.13*np.sin(27*a+35*d-2*t)+.08*np.cos(61*d-3*t)
    disk=base*turbulence*(.65+.35*np.cos(a))
    glow=np.exp(-r*2.8)*.13
    light=(disk*.9+halo*.8)*mask
    bg=(stars+glow)*mask
    rgb=np.stack([bg*.58+light*.72,bg*.48+light*.40,bg*.95+light*1.25],axis=-1)
    p.stdin.write((np.clip(rgb,0,1)**.8*255).astype(np.uint8).tobytes())
p.stdin.close()
if p.wait(): raise SystemExit(1)
