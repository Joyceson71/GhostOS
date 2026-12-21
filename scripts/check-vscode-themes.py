#!/usr/bin/env python3
"""Check canonical six-theme mapping and generated color contrast."""
import json
from pathlib import Path
import runpy
root=Path(__file__).resolve().parents[1]
mod=runpy.run_path(str(root/"scripts/generate-vscode-themes.py"))
base=root/"config/ghostos"
target=base/"vscode-extension"
palettes=json.loads((base/"themes.json").read_text())
package=json.loads((target/"package.json").read_text())
assert len(package["contributes"]["themes"])==len(palettes)==6
def lum(value):
    x=[int(value[i:i+2],16)/255 for i in (1,3,5)]
    return sum(a*b for a,b in zip([v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in x],[.2126,.7152,.0722]))
def contrast(a,b):
    return (max(lum(a),lum(b))+.05)/(min(lum(a),lum(b))+.05)
for key,palette in palettes.items():
    theme=json.loads((target/"themes"/(key+"-color-theme.json")).read_text())
    assert theme==mod["build"](key,palette)
    c=theme["colors"]
    assert c["editor.background"]==palette["background"]
    assert c["button.background"]==palette["accent"]
    assert contrast(c["editor.foreground"],c["editor.background"])>=4.5
    assert contrast(c["button.foreground"],c["button.background"])>=4.5
    assert any(t["label"]==theme["name"] for t in package["contributes"]["themes"])
print("All six VS Code themes match canonical GhostOS palettes; core contrast checks passed.")

from xml.etree import ElementTree
assert len(package["contributes"]["iconThemes"])==6
for entry in package["contributes"]["iconThemes"]:
    path=target/entry["path"]
    icon=json.loads(path.read_text())
    for item in icon["iconDefinitions"].values():
        ElementTree.parse(path.parent/item["iconPath"])
    for section in ("fileNames","fileExtensions"):
        assert set(icon[section].values())<=set(icon["iconDefinitions"])
    for key in ("file","folder","folderExpanded","rootFolder","rootFolderExpanded"):
        assert icon[key] in icon["iconDefinitions"]
product=json.loads((target/package["contributes"]["productIconThemes"][0]["path"]).read_text())
assert "explorer-view-icon" not in product["iconDefinitions"] and "search-view-icon" in product["iconDefinitions"]
assert (target/"producticons/ghostos-symbols.woff").read_bytes()[:4]==b"wOFF"
assert (target/package["icon"]).is_file()
for walkthrough in package["contributes"]["walkthroughs"]:
    for step in walkthrough["steps"]:
        ElementTree.parse(target/step["media"]["image"])
print("File icon themes, original product glyphs and welcome assets verified.")
