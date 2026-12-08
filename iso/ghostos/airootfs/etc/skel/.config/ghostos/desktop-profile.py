#!/usr/bin/env python3
"""Apply a complete visual profile using the existing Waybar process and theme palette."""
import json,sys,os,tempfile
from pathlib import Path
import shutil
c=Path(sys.argv[1]);name,wall,bg,surface,accent,fg=sys.argv[2:]
d=c/"ghostos"
profiles=json.loads((d/"desktop-profiles.json").read_text())
key=name
p=profiles[key]; layout=p["layout"]
base=json.loads((d/"waybar-base.json").read_text())
target=c/"waybar/config.jsonc"
old=json.loads(target.read_text()) if target.is_file() else {}
# Keep user-adjusted module actions and settings not owned by the visual profile.
for module,value in old.items():
 if isinstance(value,dict) and module in base and isinstance(base[module],dict):
  for k,v in value.items():
   if k.startswith("on-click") or k.startswith("on-scroll"):base[module][k]=v
 elif module not in base:base[module]=value
base.update(height=p["height"],position=p["position"],**{"margin-top":4 if p["position"]=="top" else 0,"margin-bottom":5 if p["position"]=="bottom" else 0})
base["image#ghost"].update(size=p["size"])
base["image#ghost"]["exec"]='printf \'%s\\n%s\\n\' "${XDG_CONFIG_HOME:-$HOME/.config}/waybar/identities/'+key+'.png" "GhostOS · hover for actions"'
base["custom/wordmark"].update(format="GHOSTOS\\n"+p["label"].upper(),**{"on-click-right":"ghost-theme menu","tooltip-format":"Left: controls · Right: theme switcher"})
# Waybar accepts an actual newline, not a literal backslash-n.
base["custom/wordmark"]["format"]=base["custom/wordmark"]["format"].replace("\\n","\n")
# Migrate the old terminal launcher without overwriting custom network actions.
if base["custom/terminal"].get("on-click")=="kitty --single-instance --instance-group ghostos":base["custom/terminal"]["on-click"]="kitty --single-instance --instance-group ghostos-hyde-console"
if base["network"].get("on-click")=="kitty nmtui":base["network"]["on-click"]="ghost-command --network"
if base["custom/notifications"].get("on-click")=="dunstctl history-pop":base["custom/notifications"]["on-click"]="ghost-command --notifications"
base["custom/theme"]={"format":"󰔎","tooltip":True,"tooltip-format":"Switch GhostOS appearance","on-click":"ghost-theme menu"}
base["custom/power"]={"format":"󰐥","tooltip":True,"tooltip-format":"Power menu","on-click":"ghost-power"}
base["clock#date"]["format"]="{:%a %d %b}"
base["clock"]["format"]="{:%H:%M}"
base["hyprland/workspaces"]["format"]="{icon}"
icons={
 "roman":["Ⅰ","Ⅱ","Ⅲ","Ⅳ","Ⅴ"],
 "numbers":["1","2","3","4","5"],
 "runes":["◇","△","✦","▽","○"],
 "dots":["•","•","•","•","•"],
 "moons":["☾","◐","○","◑","☽"],
}
active={"roman":"◈","numbers":"●","runes":"✷","dots":"◉","moons":"☉"}[p["workspace"]]
base["hyprland/workspaces"]["format-icons"]={str(i+1):v for i,v in enumerate(icons[p["workspace"]])}|{"active":active,"urgent":"◆","default":"◇"}
left=["group/presence","custom/wordmark","custom/terminal","custom/files","custom/browser"]
right=base["modules-right"][:]
right.insert(right.index("custom/sleep"),"custom/theme")
right.append("custom/power")
# Same controls, six genuine layout arrangements.
if layout=="gothic":
 base["modules-left"]=left+["mpris"];base["modules-center"]=["clock#date","clock","hyprland/workspaces"]
elif layout=="instrument":
 base["modules-left"]=left+["group/heartbeat","memory"];base["modules-center"]=["hyprland/workspaces","clock","clock#date"]
 right=[x for x in right if x not in ("group/heartbeat","memory")];right.insert(0,"mpris")
elif layout=="ritual":
 base["modules-left"]=left+["hyprland/workspaces"];base["modules-center"]=["clock","clock#date"]
 right.insert(0,"mpris")
elif layout=="minimal":
 base["modules-left"]=left[:2]+["hyprland/workspaces"];base["modules-center"]=["custom/terminal","custom/files","custom/browser","mpris","clock"]
 right=[x for x in right if x not in ("group/heartbeat","memory","backlight","wireplumber#mic","bluetooth")]
 # Hide optional controls inside the ghost drawer, not remove functionality.
 base["group/presence"]["modules"]+=["cpu","memory","disk","power-profiles-daemon","idle_inhibitor","backlight","wireplumber#mic","bluetooth"]
 base["custom/wordmark"]["format"]="GHOSTOS  /  LUNA"
elif layout=="field":
 base["modules-left"]=left+["hyprland/workspaces","group/heartbeat"];base["modules-center"]=["clock#date","clock"]
 right=[x for x in right if x!="group/heartbeat"];right.insert(0,"mpris")
 base["cpu"]["format"]="CPU {usage:02}%";base["memory"]["format"]="RAM {percentage:02}%"
elif layout=="astral":
 base["modules-left"]=left+["mpris"];base["modules-center"]=["hyprland/workspaces","clock","clock#date"]
# Haunt original 16 palette compatibility: default remains the existing arrangement.
if layout=="gothic":base["clock#date"]["format"]="{:%a\n%d %b}"
base["modules-right"]=right
if name in profiles:
    for section in ("modules-left","modules-center"):
        base[section]=[x for x in base[section] if x not in ("custom/terminal","custom/files","custom/browser")]
    if layout=="minimal":
        base["modules-center"]=["clock","clock#date"]
    base["custom/wordmark"]["format"]="GHOSTOS"
    base["custom/wordmark"]["tooltip-format"]=p["label"]+" · Right click: theme switcher"
    base["image#ghost"]["size"]=max(28,p["size"]-8)
    # Reference composition: emblem + workspaces left, prominent clock center, controls right.
    base["modules-left"]=["group/presence","custom/wordmark","hyprland/workspaces"]
    base["modules-center"]=["clock","clock#date"]
    base["modules-right"]=[x for x in right if x not in ("group/heartbeat","memory","mpris")]
    if layout!="minimal":
        base["modules-right"][0:0]=["group/heartbeat","memory"]
    else:
        # CPU and RAM are in the reference's compact right-hand status area.
        base["modules-right"][0:0]=["cpu","memory"]
        base["group/presence"]["modules"]=[x for x in base["group/presence"]["modules"] if x not in ("cpu","memory")]
    if layout in ("gothic","field","ritual"):
        base["clock"]["format"]="{:%H:%M}\n<span size='small' weight='normal'>{:%a, %d %b}</span>"
        base["clock"]["format"]="{:%H:%M}"
        base["modules-center"]=["clock","clock#date"]
    base["custom/wordmark"]["format"]="GHOSTOS"
    base["pulseaudio"]["format"]="{icon}"
    base["custom/wordmark"]["on-click-right"]="ghost-theme menu"
    ref=c/"waybar/reference-art"
    has_art=(ref/(key+".png")).is_file() and (ref/(key+"-clock.png")).is_file()
    if has_art:
        base["image#ghost"]["exec"]=base["image#ghost"]["exec"].replace("/waybar/identities/","/waybar/reference-art/")

# Install changes atomically so a running bar cannot see a partial JSON write.
def put(path,data):
 fd,tmp=tempfile.mkstemp(dir=path.parent,prefix=".theme-")
 with os.fdopen(fd,"w") as f:f.write(data)
 os.replace(tmp,path)
put(target,json.dumps(base,ensure_ascii=False,indent=4)+"\n")
put(d/"active-appearance.json",json.dumps({"key":key,"label":p["label"],"layout":layout,"accent":accent,"foreground":fg,"background":bg,"surface":surface,"radius":p["rounding"],"font":p["font"],"referenceArt":bool(name in profiles and has_art)},ensure_ascii=False)+"\n")
# Generate toolkit colors while preserving unrelated application preferences.
for version in ("gtk-3.0","gtk-4.0"):
    gtk=c/version
    gtk.mkdir(exist_ok=True)
    colors={"theme_selected_bg_color":accent,"theme_selected_fg_color":bg,
            "theme_bg_color":bg,"theme_fg_color":fg,
            "theme_base_color":surface,"theme_text_color":fg,
            "accent_bg_color":accent,"accent_fg_color":bg,
            "window_bg_color":bg,"window_fg_color":fg,
            "view_bg_color":surface,"view_fg_color":fg}
    put(gtk/"ghost-colors.css","".join(f"@define-color {k} {v};\n" for k,v in colors.items()))
    csspath=gtk/"gtk.css"
    css=csspath.read_text() if csspath.exists() else ""
    line='@import url("ghost-colors.css");'
    if line not in css:put(csspath,line+"\n"+css)
# KDE applications read their palette from kdeglobals. Patch only managed colors.
def rgb(value):return ",".join(str(int(value[i:i+2],16)) for i in (1,3,5))
kde=c/"kdeglobals"
ktext=kde.read_text() if kde.is_file() else ""
for group,back,fore in (("Window",bg,fg),("View",surface,fg),("Button",surface,fg),("Selection",accent,bg),("Tooltip",surface,fg)):
    heading="[Colors:"+group+"]"
    lines=ktext.splitlines()
    if heading not in lines:lines.extend(["",heading])
    start=lines.index(heading)+1
    end=next((i for i in range(start,len(lines)) if lines[i].startswith("[")),len(lines))
    values={"BackgroundNormal":rgb(back),"ForegroundNormal":rgb(fore),"DecorationFocus":rgb(accent),"DecorationHover":rgb(accent)}
    existing=lines[start:end]
    for k,v in values.items():
        found=next((i for i,l in enumerate(existing) if l.startswith(k+"=")),None)
        if found is None:existing.append(k+"="+v)
        else:existing[found]=k+"="+v
    lines[start:end]=existing
    ktext="\n".join(lines)+"\n"
put(kde,ktext)
# Use the fixed profile identity for lockscreen art and identity; keep native PAM.
lock=(d/"hyprlock-base.conf").read_text()
import re
lock=re.sub(r"(?m)^    path = .*$","    path = "+wall,lock)
lock=lock.replace("GHOSTOS / THE HAUNT","GHOSTOS / "+p["label"].upper())
lock=lock.replace("c4b6c2",accent[1:].lower()).replace("e8e1da",fg[1:].lower())
lock=lock.replace("position = 110,","position = "+str(p["lock_x"])+",")
lock=lock.replace("position = 70, 0","position = "+str(p["lock_x"]-40)+", 0")
lock=lock.replace("080611e8",bg[1:].lower()+"f2").replace("101014ff",surface[1:].lower()+"ff")
lock=lock.replace("676074ff",accent[1:].lower()+"80").replace("f4edffff",fg[1:].lower()+"ff")
put(c/"hypr/hyprlock.conf",lock)
# Append profile rules to generated palette. The transparent bar stays transparent.
font=p["font"]
shape={"gothic":0,"instrument":12,"ritual":0,"minimal":20,"field":1,"astral":18}[layout]
clock={"gothic":28,"instrument":23,"ritual":25,"minimal":17,"field":22,"astral":25}[layout]
margin=max(3,(p["height"]-32)//2)
css=f"""
/* Full desktop profile: {key} */
#custom-wordmark {{ font-family: "{font}", sans-serif; font-size: {17 if layout=="gothic" else 13}px; letter-spacing: {2 if layout in ("gothic","astral") else 1}px; color: {fg}; margin: {margin}px 5px {margin}px 0; padding: 0 9px 0 0; border-right-color: {accent}; }}
#image.ghost {{ padding: 0 2px; -gtk-icon-shadow: 0 0 4px {accent}; }}
#clock.date {{ font-family: "{font}", sans-serif; font-size: 11px; color: {fg}; padding: 0 5px; }}
#clock:not(.date) {{ font-family: "{font}", sans-serif; font-size: {clock}px; padding: 0 {12 if layout=="minimal" else 23}px; background-image: url("identities/{key}-clock.png"); background-size: 100% 100%; color: {fg}; text-shadow: 0 0 6px {accent}, 1px 2px #000000; }}
#workspaces button {{ border-radius: {shape}px; border: 1px solid transparent; border-bottom-color: {accent}; margin: {margin}px 1px; padding: 0 3px; min-width: {16 if layout=="minimal" else 20}px; }}
#workspaces button label {{ font-family: "{font}", "JetBrainsMono Nerd Font", sans-serif; font-size: {15 if layout!="minimal" else 13}px; }}
#workspaces button.active {{ border: 1px solid {accent}; border-radius: {shape}px; color: {accent}; background: transparent; }}
#custom-terminal, #custom-files, #custom-browser {{ margin: {margin}px 0; border-bottom: 1px solid {accent}; color: {fg}; padding: 0 5px; }}
#custom-sleep, #custom-seal, #custom-theme, #custom-power {{ font-family: "JetBrainsMono Nerd Font", sans-serif; font-size: 18px; padding: 0 5px; margin: {margin}px 1px; border: 1px solid {accent}; border-radius: {shape}px; color: {fg}; background: transparent; }}
#custom-sleep:hover, #custom-seal:hover, #custom-theme:hover, #custom-power:hover {{ color: #ffffff; text-shadow: 0 0 7px {accent}; }}
#cpu, #memory {{ color: {accent}; font-size: 12px; }}
"""
if layout=="minimal":css+="#clock:not(.date) { background-image: none; }\n#workspaces button { border: none; }\n#workspaces button.active { border-bottom: 2px solid "+accent+"; }\n#custom-wordmark { border-right: none; }\n"
elif layout=="field":css+="#cpu, #memory { border-top: 1px solid "+accent+"; border-bottom: 1px solid "+accent+"; }\n"
elif layout=="ritual":css+="#workspaces button { border-top: 1px solid "+accent+"; }\n"
elif layout=="instrument":css+="#cpu, #memory { border: 1px solid "+accent+"; border-radius: 8px; margin: 11px 2px; }\n"
elif layout=="astral":css+="#workspaces button { border: 1px solid "+accent+"; }\n"
if name in profiles:
    # Edge ornamentation belongs to the theme, not the wallpaper. Keep the actual bar transparent.
    ornament="reference-art" if has_art else "identities"
    radius={"gothic":2,"instrument":10,"ritual":1,"minimal":12,"field":0,"astral":17}[layout]
    css+=f"""
/* Reference composition */
window#waybar {{ background: transparent; }}
#custom-wordmark {{ font-size: 14px; letter-spacing: 2px; border-right: none; margin: 0 8px; }}
#clock:not(.date) {{ background-image: url("{ornament}/{key}-clock.png"); background-size: 100% 100%; background-repeat: no-repeat; background-position: center; padding: 0 38px; font-size: {clock}px; }}
#clock.date {{ padding: 0 4px; }}
#workspaces {{ margin-left: 4px; }}
#workspaces button {{ border-radius: {radius}px; margin: 13px 1px; padding: 0 7px; }}
#custom-theme, #custom-sleep, #custom-seal, #custom-power {{ border-radius: {radius}px; border: none; padding: 0 6px; margin: 12px 0; }}
#custom-theme:hover, #custom-sleep:hover, #custom-seal:hover, #custom-power:hover {{ border-bottom: 1px solid {accent}; }}
"""
    if layout=="minimal":
        css+="#clock:not(.date) { background-image: none; padding: 0 8px; }\n#workspaces button { border: none; padding: 0 4px; margin: 5px 1px; }\n"
    elif layout=="astral":
        css+=f".modules-left, .modules-right {{ border-top: 1px solid {accent}; border-bottom: 1px solid {accent}; border-radius: 16px; }}\n"
    elif layout=="gothic":
        css+=f"#workspaces button.active {{ border: 1px solid {accent}; border-radius: 6px; }}\n"
    elif layout=="field":
        css+=f"#workspaces button {{ border: 1px solid {accent}; border-radius: 0; }}\n"
# Calm, readable system chrome. Preserve all actions and artwork assets.
css+=f"""
/* GhostOS system chrome */
window#waybar {{ background: transparent; color: {fg}; }}
.modules-left, .modules-center, .modules-right {{ background: transparent; border: none; }}
#image.ghost {{ -gtk-icon-shadow: none; padding: 0 3px; }}
#custom-wordmark {{ font-family: "DejaVu Sans",sans-serif; font-size: 12px; letter-spacing: 1px; color: {fg}; margin: 0 5px; padding: 0 6px; text-shadow: 0 1px 3px #000000; }}
#clock:not(.date) {{ font-family: "JetBrainsMono Nerd Font",monospace; font-size: 18px; padding: 0 9px; margin: 0; background-image: none; color: {fg}; text-shadow: 0 1px 3px #000000; }}
#clock.date {{ font-family: "DejaVu Sans",sans-serif; font-size: 11px; color: {fg}; }}
#workspaces button {{ border: 1px solid transparent; padding: 0 6px; margin: 6px 1px; min-width: 16px; border-radius: 6px; color: {fg}; text-shadow: 0 1px 3px #000000; }}
#workspaces button label {{ font-size: 13px; }}
#workspaces button.active {{ background: transparent; color: {accent}; border: 1px solid {accent}; text-shadow: 0 1px 3px #000000; }}
#workspaces button.empty {{ color: alpha({fg},.62); }}
#workspaces button.urgent {{ color: #ff879f; }}
#cpu, #memory, #custom-theme, #custom-sleep, #custom-seal, #custom-power {{ border: none; background: transparent; margin: 0; padding: 0 5px; color: {fg}; }}
#cpu, #memory {{ font-size: 11px; }}
#custom-theme, #custom-sleep, #custom-seal, #custom-power {{ font-size: 16px; }}
#network, #bluetooth, #backlight, #wireplumber, #pulseaudio, #battery, #custom-notifications {{ padding: 0 5px; color: {fg}; }}
#network.disconnected, #pulseaudio.muted, #bluetooth.disabled, #bluetooth.off, #wireplumber.mic.muted {{ color: alpha({fg},.62); }}
#battery.warning, #custom-notifications.paused {{ color: #efc78e; }}
#battery.critical, #privacy {{ color: #ff879f; }}
#battery.charging, #battery.plugged {{ color: {accent}; }}
tooltip, menu {{ background: {surface}; color: {fg}; border: 1px solid {accent}; border-radius: 9px; }}
tooltip label, menuitem {{ color: {fg}; }}
menuitem:hover {{ background: {bg}; }}
"""
with (c/"waybar/ghost-theme.css").open("a") as f:f.write(css)
