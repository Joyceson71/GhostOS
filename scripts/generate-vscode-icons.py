#!/usr/bin/env python3
"""Original GhostOS file icons and product glyphs. Font build needs fontTools."""
from pathlib import Path
import argparse
import json
import math
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"config/ghostos"
TARGET=BASE/"vscode-extension"
LABELS={"haunt":"The Haunt","spectre-core":"Spectre Core","obsidian-ritual":"Obsidian Ritual","luna-drift":"Luna Drift","corpsefield":"Corpsefield","celestial-phantom":"Celestial Phantom"}
GHOST='M4 19V10a8 8 0 0 1 16 0v9l-4-2.5-4 3-4-3z'
# Original vector artwork, with consistent silhouettes and language markings.
def svg(shape,accent,background,detail=""):
    return '<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" viewBox="0 0 24 24"><path d="'+shape+'" fill="'+accent+'" stroke="'+accent+'" stroke-linejoin="round" stroke-width=".5"/>'+detail+'</svg>\n'
def generate():
    palettes=json.loads((BASE/"themes.json").read_text())
    for key,p in palettes.items():
        accent,bg=p["accent"],p["background"]
        dest=TARGET/"icons"/key;dest.mkdir(parents=True,exist_ok=True)
        eyes=f'<g fill="{bg}"><ellipse cx="9" cy="10" rx="1.2" ry="2"/><ellipse cx="15" cy="10" rx="1.2" ry="2"/></g>'
        (dest/"file.svg").write_text(svg(GHOST,accent,bg,eyes))
        for name,mark,color in (("code","&lt;/&gt;",accent),("python","PY","#A3D9A5"),("typescript","TS","#9EC9FF"),("javascript","JS","#F1D49B"),("web","&lt;&gt;","#F38B85"),("style","CSS","#C5B6ED"),("data","{ }","#8FD8DC"),("shell","&gt;_","#A3D9A5"),("doc","MD",accent),("image","IMG","#AEB9FF"),("git","GIT","#FF929F"),("config","CFG","#C4B6C2"),("lock","LOCK","#F1D49B")):
            # Rounded spectral file silhouette; readable abbreviated language mark.
            shape="M4 20V6Q4 3 7 3H15L20 8V20L16 18L12 21L8 18Z"
            text=f'<path d="M15 3V8H20" fill="none" stroke="{bg}" stroke-width="1"/><text x="12" y="14.5" text-anchor="middle" font-family="sans-serif" font-weight="bold" font-size="{5 if len(mark)>4 else 6}" fill="{bg}">{mark}</text>'
            (dest/(name+".svg")).write_text(svg(shape,color,bg,text))
        folder="M2 6Q2 4 4 4H10L13 7H20Q22 7 22 9V19H2Z"
        opened="M2 6V18H5L8 10H22L19 20H3Q2 20 2 18Z"
        folder_detail=f'<g fill="{bg}"><ellipse cx="9" cy="13" rx="1.2" ry="1.8"/><ellipse cx="15" cy="13" rx="1.2" ry="1.8"/></g>'
        (dest/"folder.svg").write_text(svg(folder,accent,bg,folder_detail))
        (dest/"folder-open.svg").write_text(svg(opened,accent,bg,folder_detail))
        defs={p.stem:{"iconPath":"./"+key+"/"+p.name} for p in sorted(dest.glob("*.svg"))}
        icons={"iconDefinitions":defs,"file":"file","folder":"folder","folderExpanded":"folder-open","rootFolder":"folder","rootFolderExpanded":"folder-open","hidesExplorerArrows":False,
               "fileExtensions":{ext:kind for kind,exts in {
                   "python":"py pyw pyi","typescript":"ts tsx","javascript":"js jsx mjs cjs","web":"html htm xml svg","style":"css scss sass less","data":"json jsonc yaml yml toml csv","shell":"sh bash zsh fish","doc":"md mdx txt rst","image":"png jpg jpeg webp gif ico","code":"c cpp h hpp rs go java lua php rb sql","lock":"lock pem crt"}.items() for ext in exts.split()},
               "fileNames":{".gitignore":"git",".gitattributes":"git",".gitmodules":"git","package.json":"javascript","tsconfig.json":"typescript","pyproject.toml":"python","dockerfile":"config","makefile":"config","readme.md":"doc","license":"doc",".env":"lock","package-lock.json":"lock","pnpm-lock.yaml":"lock"}}
        (TARGET/"icons"/(key+"-file-icon-theme.json")).write_text(json.dumps(icons,indent=2)+"\n")

def font():
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    # Polygon-only original designs; glyphs are drawn in a 1000 unit square.
    shapes={}
    def poly(points):return points
    def rect(x,y,w,h):return [(x,y),(x+w,y),(x+w,y+h),(x,y+h)]
    def circle(x,y,r,reverse=False):
        pts=[(round(x+r*math.cos(i*math.pi/12)),round(y+r*math.sin(i*math.pi/12))) for i in range(24)]
        return pts[::-1] if reverse else pts
    ghost=[(180,160),(180,560),(230,720),(340,825),(500,860),(660,825),(770,720),(820,560),(820,160),(660,270),(500,145),(340,270)]
    shapes["ghost"]=[ghost[::-1],circle(390,580,58,True),circle(610,580,58,True)]
    shapes["search"]=[circle(440,580,285),circle(440,580,190,True),[(590,370),(675,455),(865,235),(780,150)]]
    shapes["branch"]=[rect(270,200,80,560),rect(350,450,280,75),rect(570,480,75,245),circle(310,790,100),circle(310,180,100),circle(610,780,100)]
    shapes["run"]=[[(275,160),(275,840),(820,500)]]
    shapes["extensions"]=[rect(170,540,300,300),rect(170,160,300,300),rect(550,160,300,300),[(530,690),(690,850),(850,690),(690,530)]]
    shapes["settings"]=[circle(500,500,330),circle(500,500,160,True)]+[[(round(500+r*math.cos(a+d)),round(500+r*math.sin(a+d))) for r,d in [(280,-.14),(410,-.14),(410,.14),(280,.14)]] for a in [i*math.pi/4 for i in range(8)]]
    shapes["terminal"]=[rect(120,160,760,680),list(reversed(rect(195,235,610,530))),[(270,620),(335,685),(505,500),(335,315),(270,380),(390,500)],rect(520,340,185,65)]
    glyphs={".notdef":TTGlyphPen(None).glyph()}
    for name,contours in shapes.items():
        pen=TTGlyphPen(None)
        for points in contours:
            pen.moveTo(points[0])
            for point in points[1:]:pen.lineTo(point)
            pen.closePath()
        glyphs[name]=pen.glyph()
    names=list(shapes)
    builder=FontBuilder(1000,isTTF=True)
    builder.setupGlyphOrder([".notdef"]+names);builder.setupCharacterMap({0xE900+i:n for i,n in enumerate(names)})
    builder.setupGlyf(glyphs);builder.setupHorizontalMetrics({n:(1000,0) for n in glyphs})
    builder.setupHorizontalHeader(ascent=900,descent=-100)
    builder.setupNameTable({"familyName":"GhostOS Symbols","styleName":"Regular","uniqueFontIdentifier":"GhostOSSymbols-1","fullName":"GhostOS Symbols","psName":"GhostOSSymbols"})
    builder.setupOS2(sTypoAscender=900,sTypoDescender=-100,usWinAscent=900,usWinDescent=100)
    builder.setupPost()
    # Stable timestamps so regeneration is reproducible.
    builder.font["head"].created=builder.font["head"].modified=2082844800
    builder.font.recalcTimestamp=False
    out=TARGET/"producticons";out.mkdir(exist_ok=True)
    builder.font.flavor="woff";builder.save(out/"ghostos-symbols.woff")
    aliases={"ghost":["files","explorer-view-icon"],"search":["search","search-view-icon"],"branch":["source-control","scm-view-icon"],"run":["debug-alt","debug-view-icon"],"extensions":["extensions","extensions-view-icon"],"settings":["settings-gear","manage"],"terminal":["terminal","terminal-view-icon"]}
    icon_defs={alias:{"fontCharacter":"\\"+format(0xE900+names.index(name),"x")} for name,ids in aliases.items() for alias in ids}
    (out/"ghostos-product-icon-theme.json").write_text(json.dumps({"fonts":[{"id":"ghostos-symbols","src":[{"path":"./ghostos-symbols.woff","format":"woff"}],"weight":"normal","style":"normal"}],"iconDefinitions":icon_defs},indent=2)+"\n")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--font",action="store_true");args=p.parse_args()
    generate()
    if args.font:font()
