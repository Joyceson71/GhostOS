#!/usr/bin/env python3
"""Rebuild the photographic horror collection from pinned source images.

No generative drawing, external fonts or runtime network access is needed.
The committed PNGs are the normal build inputs. This optional maintenance
command verifies the source hashes before producing cropped/graded variants.
"""
import argparse
import hashlib
import json
from pathlib import Path
import urllib.request
from PIL import Image, ImageOps, ImageEnhance, ImageFilter

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"branding/wallpapers"
SIZE=(1920,1080)
TONES={
    "violet":((5,4,11),(55,42,80),(169,155,194)),
    "cold":((4,7,10),(38,55,64),(154,176,183)),
    "blood":((9,4,7),(72,29,38),(181,144,140)),
    "ash":((4,5,8),(49,49,54),(183,185,190)),
    "moss":((5,8,6),(42,56,44),(154,166,145)),
    "sepia":((8,6,5),(65,47,38),(180,162,141)),
}

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def render(im, entry):
    im=ImageOps.exif_transpose(im).convert("RGB")
    # Crop the photograph, not a synthetic drawing; retain its original texture.
    zoom=entry.get("zoom",1.0)
    if zoom>1:
        w,h=im.size
        cw,ch=int(w/zoom),int(h/zoom)
        x=int((w-cw)*entry.get("x",.5))
        y=int((h-ch)*entry.get("y",.5))
        im=im.crop((x,y,x+cw,y+ch))
    im=ImageOps.fit(im,SIZE,Image.Resampling.LANCZOS,
                    centering=(entry.get("x",.5),entry.get("y",.5)))
    if entry.get("mirror"):
        im=ImageOps.mirror(im)
    if entry["tone"]!="original":
        tone=TONES[entry["tone"]]
        gray=ImageOps.grayscale(im)
        gray=ImageOps.autocontrast(gray,cutoff=.4)
        gray=gray.point(lambda n:round(255*(n/255)**1.18))
        graded=ImageOps.colorize(gray,*tone[:1],white=tone[2],mid=tone[1],midpoint=125)
        im=Image.blend(graded,ImageEnhance.Brightness(ImageEnhance.Color(im).enhance(.22)).enhance(.68),.17)
        # A restrained optical vignette keeps edges dark without hiding the subject.
        small=Image.new("L",(480,270))
        small.putdata([round(min(110,((x-240)/310)**2*55+((y-135)/190)**2*55)) for y in range(270) for x in range(480)])
        mask=small.resize(SIZE,Image.Resampling.BILINEAR)
        im=Image.composite(Image.new("RGB",SIZE,tone[0]),im,mask)
    return im

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir",type=Path,default=Path.home()/".cache/ghostos/photo-sources")
    parser.add_argument("--download",action="store_true",help="Fetch missing pinned source photographs")
    args=parser.parse_args()
    manifest=json.loads((OUT/"credits.json").read_text())
    for entry in manifest["wallpapers"]:
        src=manifest["sources"][entry["source"]]
        if "repo_path" in src:
            p=ROOT/src["repo_path"]
        else:
            p=args.source_dir/src["cache_file"]
            if not p.exists() and args.download:
                p.parent.mkdir(parents=True,exist_ok=True)
                req=urllib.request.Request(src["url"],headers={"User-Agent":"GhostOSWallpaper/1.0 (licensed artwork rebuild)"})
                with urllib.request.urlopen(req,timeout=45) as response:
                    data=response.read(40*1024*1024+1)
                if len(data)>40*1024*1024 or hashlib.sha256(data).hexdigest()!=src["sha256"]:
                    raise ValueError("Source hash or size mismatch: "+src["title"])
                p.write_bytes(data)
        if sha(p)!=src["sha256"]:
            raise ValueError("Source hash mismatch: "+str(p))
        dest=OUT/entry["file"]
        with Image.open(p) as im:
            result=render(im,entry)
        dest.parent.mkdir(parents=True,exist_ok=True)
        result.save(dest,compress_level=6)
        print(dest.relative_to(OUT),flush=True)
    (OUT/"phantom.png").write_bytes((OUT/"themes/phantom.png").read_bytes())

if __name__=="__main__":
    main()
