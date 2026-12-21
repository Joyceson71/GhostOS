from pathlib import Path
import json, math, random, textwrap
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import argparse
parser=argparse.ArgumentParser(description="Generate original Luna OS reflection wallpapers and theme icons.")
parser.add_argument("--output",type=Path,required=True)
args=parser.parse_args()
root=args.output.resolve()
root.mkdir(parents=True,exist_ok=True)
for sub in ("wallpapers","icons"): (root/sub).mkdir(exist_ok=True)
themes=json.loads((Path(__file__).resolve().parents[1]/"branding/wallpapers/theme-manifest.json").read_text())
(root/"manifest.json").write_text(json.dumps(themes,ensure_ascii=False,indent=2)+"\n")
W,H=2560,1440
serif=next(str(p) for p in (Path("/usr/share/fonts/TTF/DejaVuSerif.ttf"),Path("/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf")) if p.is_file())
sans=next(str(p) for p in (Path("/usr/share/fonts/TTF/DejaVuSans.ttf"),Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")) if p.is_file())
def rgb(v): return np.array([int(v[k:k+2],16) for k in (1,3,5)],dtype=np.float32)
def font(path,n): return ImageFont.truetype(path,n)
def noise(w,h,small,rng):
    a=rng.random((small,small),dtype=np.float32)
    return np.asarray(Image.fromarray((a*255).astype(np.uint8)).resize((w,h),Image.Resampling.BICUBIC),dtype=np.float32)/255
def render(t,i):
    rng=np.random.default_rng(4100+i*441)
    pr=random.Random(991+i*37)
    X=np.linspace(0,1,W,dtype=np.float32)[None,:]; Y=np.linspace(0,1,H,dtype=np.float32)[:,None]
    ctop=rgb(t["sky"])*.58; cbottom=rgb(t["horizon"])
    g=np.clip(Y*1.18,0,1)**1.6
    sky=np.broadcast_to((1-g[...,None])*ctop+g[...,None]*cbottom,(H,W,3)).copy()
    mx=[.748,.754,.76,.75,.752,.755][i];my=[.32,.306,.32,.324,.29,.327][i]
    halo=np.exp(-(((X-mx)*1.55)**2+(Y-my)**2)/.03)
    sky+=halo[...,None]*rgb(t["moon"])[None,None,:]*.12
    sky+=(noise(W,H,15,rng)-.5)[...,None]*8
    sky+=rng.normal(0,.7,(H,W,1)).astype(np.float32)
    im=Image.fromarray(np.clip(sky,0,255).astype(np.uint8),"RGB").convert("RGBA")
    del sky
    # A delicate natural star field; fewer stars at the horizon.
    stars=Image.new("RGBA",(W,H));sd=ImageDraw.Draw(stars)
    for n in range(440 if t["scene"]!="dawn" else 210):
        x=pr.randrange(W);y=pr.randrange(int(H*.65));a=int(pr.uniform(25,165)*(1-y/(H*.85)))
        r=pr.choices([.65,1,1.8,2.6],[64,25,9,2])[0]
        sd.ellipse((x-r,y-r,x+r,y+r),fill=(230,238,255,a))
        if r>2:
            sd.line((x-6,y,x+6,y),fill=(240,245,255,a//3),width=1)
            sd.line((x,y-6,x,y+6),fill=(240,245,255,a//3),width=1)
    im=Image.alpha_composite(im,stars)
    # An original, textured lunar sphere with different illumination phases.
    R=int(H*[.158,.18,.151,.156,.17,.145][i]); D=2*R+4
    q=np.linspace(-1.01,1.01,D,dtype=np.float32);xx,yy=np.meshgrid(q,q)
    rr=xx*xx+yy*yy;z=np.sqrt(np.maximum(0,1-rr))
    phase=t["phase"]; dx=math.sqrt(max(0,1-(2*phase-1)**2));dz=2*phase-1
    if i in (1,3,5):dx=-dx
    lum=np.clip(xx*dx+z*dz,0,1)
    tex=.55*noise(D,D,11,rng)+.3*noise(D,D,31,rng)+.15*noise(D,D,87,rng)
    # crater markings embedded in the synthetic surface
    for k in range(63):
        cx,cy=rng.uniform(-.87,.87,2);cr=rng.uniform(.015,.095)
        dist=np.sqrt((xx-cx)**2+(yy-cy)**2)
        tex-=np.exp(-((dist/cr)**2))*rng.uniform(.025,.14)
        tex+=np.exp(-((dist/cr-1)*5)**2)*.035
    illum=(.045+.955*np.power(lum,.58))*(.67+.45*tex)
    col=rgb(t["moon"]);surface=illum[...,None]*col + (tex[...,None]-.5)*9
    alpha=np.clip((1-np.sqrt(rr))*R,0,1)*255
    lunar=Image.fromarray(np.dstack((np.clip(surface,0,255),alpha)).astype(np.uint8),"RGBA")
    im.alpha_composite(lunar,(int(mx*W)-R-2,int(my*H)-R-2))
    # Landscapes use locally generated silhouettes, not stock imagery.
    d=ImageDraw.Draw(im)
    def ridge(base,amp,seed,color,kind):
        r=np.random.default_rng(seed);xs=np.linspace(0,W,22 if kind!="desert" else 9)
        heights=r.uniform(-1,1,len(xs));x=np.arange(0,W+1,8)
        ys=base+amp*np.interp(x,xs,heights)
        if kind=="desert":ys=base+amp*(np.sin(x/W*math.pi*2+seed)+.36*np.sin(x/W*math.pi*4+1))
        else:ys+=amp*.18*np.sin(x/W*math.pi*34+seed)
        d.polygon([(0,H),*[(int(a),int(b)) for a,b in zip(x,ys)],(W,H)],fill=tuple(rgb(color).astype(int))+(255,))
    scene=t["scene"]
    ridge(H*.69,H*.055,25+i,t["land"][0],scene)
    ridge(H*.77,H*.066,57+i,t["land"][1],scene)
    if scene in ("lake","forest"):
        # Still water, with a subdued broken line of moonlight.
        d.rectangle((0,int(H*.82),W,H),fill=tuple(rgb(t["land"][2]).astype(int))+(255,))
        for j in range(120):
            y=pr.randint(int(H*.824),H-1);rel=(y-H*.82)/(H*.18)
            x=int(mx*W+pr.gauss(0,W*(.018+.035*rel)))
            width=pr.randint(6,round(25+90*rel))
            col=tuple(np.clip(rgb(t["land"][1])+rgb(t["moon"])*pr.uniform(.016,.077),0,255).astype(int))
            d.line((x-width,y,x+width,y),fill=col+(255,),width=pr.choice([1,2,3]))
        if scene=="forest":
            for k in range(42):
                x=pr.randrange(W);base=pr.randint(int(H*.78),int(H*.87));size=pr.randint(42,135)
                if x<W*.47: size=int(size*.6)
                d.rectangle((x-2,base-size,x+2,base),fill=t["land"][2])
                for j in range(3):
                    y=base-size+j*size*.22;wid=(j+1)*size*.14
                    d.polygon([(x,int(y)),(int(x-wid),int(y+size*.49)),(int(x+wid),int(y+size*.49))],fill=t["land"][2])
    else:
        ridge(H*.9,H*.055,108+i,t["land"][2],scene)
    # Controlled left-side shading keeps Scripture comfortably readable.
    shade=Image.new("RGBA",(W,H)); a=np.clip((.66-X)/.66,0,1)**1.7
    arr=np.zeros((H,W,4),np.uint8);arr[:,:,3]=np.broadcast_to((a*158).astype(np.uint8),(H,W))
    im=Image.alpha_composite(im,Image.fromarray(arr,"RGBA"));del arr
    d=ImageDraw.Draw(im)
    body=font(serif,65);small=font(sans,29)
    maxwidth=int(W*.43); lines=[]; words=t["reflection"].split();line=""
    for word in words:
        trial=(line+" "+word).strip()
        if d.textlength(trial,font=body)>maxwidth and line:lines.append(line);line=word
        else:line=trial
    if line:lines.append(line)
    lh=86; bx=int(W*.078); by=int(H*.50-lh*len(lines)/2)
    ac=tuple(rgb(t["accent"]).astype(int)); fg=tuple(rgb(t["foreground"]).astype(int))
    d.line((bx,by-47,bx+118,by-47),fill=ac+(255,),width=3)
    for j,line in enumerate(lines):
        d.text((bx,by+j*lh),line,font=body,fill=fg+(255,),stroke_width=1,stroke_fill=(18,22,34,190))
    d.text((bx,by+len(lines)*lh+28),t["ref"],font=small,fill=ac+(255,))
    out=root/"wallpapers"/(t["key"]+".png")
    im.convert("RGB").save(out,optimize=False,compress_level=6)
    # Moon and cross: legible, peaceful desktop emblem, transparent PNG.
    icon=Image.new("RGBA",(384,384));di=ImageDraw.Draw(icon)
    di.ellipse((24,24,360,360),fill=tuple(rgb(t["surface"]).astype(int))+(220,),outline=ac+(210,),width=5)
    di.ellipse((80,78,298,296),fill=ac+(255,))
    di.ellipse((155,52,332,229),fill=tuple(rgb(t["surface"]).astype(int))+(255,))
    di.rounded_rectangle((259,110,271,192),radius=5,fill=fg+(255,))
    di.rounded_rectangle((237,135,293,147),radius=5,fill=fg+(255,))
    icon.save(root/"icons"/(t["key"]+".png"))
    print("Created",out.name,out.stat().st_size,flush=True)
    return im.convert("RGB").resize((640,360),Image.Resampling.LANCZOS)
previews=[]
for i,t in enumerate(themes):previews.append(render(t,i))
sheet=Image.new("RGB",(1280,1080),"#10131b")
for i,img in enumerate(previews):sheet.paste(img,((i%2)*640,(i//2)*360))
sheet.save(root/"preview.jpg",quality=86)
print("Six original 2560x1440 reflection wallpapers + matching emblems staged.",flush=True)

for t in themes:
    clock=Image.new("RGBA",(480,100));d=ImageDraw.Draw(clock)
    col=t["accent"];rgb_=tuple(int(col[a:a+2],16) for a in (1,3,5))
    d.rounded_rectangle((12,15,468,85),radius=32,outline=rgb_+(65,),width=2)
    d.arc((20,30,60,70),60,300,fill=rgb_+(150,),width=3)
    d.line((421,50,449,50),fill=rgb_+(90,),width=2)
    clock.save(root/"icons"/(t["key"]+"-clock.png"))
