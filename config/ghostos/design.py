"""Shared GhostOS interface tokens. Theme colors, stable interaction design."""
import json
from pathlib import Path
import re

DEFAULT={"background":"#080910","surface":"#131522","foreground":"#E9E8F6","accent":"#C5B6ED","label":"GhostOS"}
def tokens(path):
    result=DEFAULT.copy()
    try:
        data=json.loads(Path(path).read_text())
        if not isinstance(data,dict):return result
        for key in ("background","surface","foreground","accent"):
            if re.fullmatch(r"#[0-9a-fA-F]{6}",str(data.get(key,""))):result[key]=data[key]
        if isinstance(data.get("label"),str):result["label"]=data["label"][:80]
    except (OSError,ValueError,TypeError):pass
    return result

def stylesheet(theme):
    bg,surface,fg,accent=(theme[k] for k in ("background","surface","foreground","accent"))
    return f"""
window {{ background:{bg}; color:{fg}; }}
label {{ color:{fg}; }}
* {{ font-family:"DejaVu Sans",sans-serif; }}
.hero,.title {{ font-size:23px; font-weight:700; color:{fg}; }}
.heading {{ font-size:14px; font-weight:700; color:{fg}; }}
.hint,.subtitle,.muted {{ font-size:12px; color:{fg}; opacity:.85; }}
.card {{ background:{surface}; border:1px solid alpha({accent},.16); border-radius:10px; }}
button,entry,combobox button {{ background:{surface}; color:{fg}; border:1px solid alpha({accent},.22); border-radius:8px; padding:8px 12px; box-shadow:none; }}
button:hover {{ border-color:{accent}; background:mix({surface},{accent},.08); }}
button:focus,entry:focus {{ border-color:{accent}; box-shadow:inset 0 0 0 1px {accent}; }}
button:disabled {{ opacity:.45; }}
button:checked, row:selected {{ background:mix({surface},{accent},.12); color:{fg}; }}
entry selection, textview text selection {{ background:{accent}; color:{bg}; }}
notebook header,notebook stack,list {{ background:{bg}; color:{fg}; }}
notebook tab:checked {{ background:{surface}; border-bottom:2px solid {accent}; }}
notebook tab:checked label {{ color:{accent}; }}
scrollbar slider {{ background:alpha({accent},.75); min-width:5px; border:none; }}
textview,textview text {{ background:{surface}; color:{fg}; }}
"""
