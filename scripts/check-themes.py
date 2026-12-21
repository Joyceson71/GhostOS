#!/usr/bin/env python3
"""Exercise all desktop palettes without touching the user's desktop."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

root=Path(__file__).resolve().parents[1]
themes=json.loads((root/"config/ghostos/themes.json").read_text())
assert set(themes)=={"luna-drift","faithful-witness","lesser-light","moonlit-refuge","night-of-praise","eternal-light"}
bar=json.loads((root/"config/waybar/config.jsonc").read_text())
assert bar["height"]==43
assert "group/presence" in bar["modules-left"] and "custom/ghost" not in bar
assert bar["image#ghost"]["interval"]==0
assert bar["group/presence"]["modules"][:6]==["image#ghost","custom/windows","custom/wallpaper","custom/clipboard","custom/capture","custom/shield"]
assert bar["group/heartbeat"]["modules"]==["cpu","disk","power-profiles-daemon","idle_inhibitor","temperature"]
for group in ("group/presence","group/heartbeat"):
    drawer=bar[group]["drawer"]
    assert drawer["click-to-reveal"] is False and drawer["start-expanded"] is False
    assert drawer["reveal-delay"]>=100 and drawer["transition-duration"]<=300
assert bar["clock"]["calendar"]["mode"]=="month"
assert bar["custom/wallpaper"]["on-click"]=="ghost-wallpaper next"
assert bar["custom/wallpaper"]["on-click-right"]=="ghost-wallpaper menu"
assert bar["backlight"]["min-brightness"]>=5
assert bar["wireplumber#mic"]["node-type"]=="Audio/Source"
assert bar["wireplumber#mic"]["scroll-step"]==0
assert bar["custom/windows"]["on-click"].endswith(" windows")
assert bar["custom/capture"]["on-click-right"].endswith(" capture-save")
assert bar["mpris"]["interval"]==0
assert bar["disk"]["paths"]==["/"]
assert {m["type"] for m in bar["privacy"]["modules"]}=={"screenshare","audio-in"}
assert bar["custom/notifications"]["on-click"]=="ghost-command --notifications"
assert bar["custom/notifications"]["interval"]>=30
assert bar["custom/notifications"]["on-click-right"]=="dunstctl set-paused toggle"

assert (root/"config/waybar/ghost-logo.png").read_bytes()==(root/"config/quickshell/ghostos/ghost-logo.png").read_bytes()
assert bar["hyprland/workspaces"]["format"]=="{icon}"
assert bar["hyprland/workspaces"]["format-icons"]["active"]=="☉"
assert "custom/sleep" in bar["modules-right"]
assert "memory" in bar["modules-right"] and "{usage:02}%" in bar["cpu"]["format"]
assert "custom/wordmark" in bar["modules-left"]
assert not any(x in bar["modules-left"] for x in ("custom/terminal","custom/files","custom/browser"))
assert bar["modules-center"]==["clock","clock#date"]
assert bar["custom/sleep"]["on-click"]=="systemctl suspend"
assert bar["custom/seal"]["on-click"]=="hyprlock"
assert bar["custom/seal"]["on-click-right"]=="ghost-power"
assert all(module in bar["modules-right"] for module in ("tray","cpu","memory","network","pulseaudio","battery","custom/seal"))

assert (root/"config/ghostos/active-theme").read_text().strip()=="luna-drift"
def luminance(color):
    c=[int(color[i:i+2],16)/255 for i in (1,3,5)]
    return sum(x*y for x,y in zip((v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in c),(.2126,.7152,.0722)))
def contrast(a,b):
    x,y=sorted((luminance(a),luminance(b)))
    return (y+.05)/(x+.05)
with tempfile.TemporaryDirectory() as temp:
    # Exercise DND display without modifying the live notification service.
    import os
    fake=Path(temp)/"bin"
    fake.mkdir()
    stub=fake/"dunstctl"
    stub.write_text('#!/bin/sh\ncase "$DND_FIXTURE" in unavailable) exit 1;; *) printf "%s\\\n" "$DND_FIXTURE";; esac\n')
    stub.chmod(0o755)
    for status,state in (("true","paused"),("false","ready"),("unavailable","unavailable")):
        env=dict(os.environ,PATH=str(fake)+":"+os.environ["PATH"],DND_FIXTURE=status)
        result=json.loads(subprocess.check_output(["bash",str(root/"config/waybar/notifications.sh")],env=env,text=True))
        assert result["class"]==state and result["text"] and result["tooltip"]
    config=Path(temp)/"config"
    shutil.copytree(root/"config",config)
    css=config/"waybar/style.css"
    sentinel="/* Custom rule after generated block */"
    css.write_text(css.read_text()+"\n"+sentinel+"\n")
    order=["luna-drift","faithful-witness","lesser-light","moonlit-refuge","night-of-praise","eternal-light"]
    active=config/"ghostos/active-theme"
    def cycle(action):
        subprocess.run(["bash",str(root/"tools/ghost-theme"),"--prepare",str(config),action],check=True,stdout=subprocess.DEVNULL)
        return active.read_text().strip()
    assert subprocess.check_output(["bash",str(root/"tools/ghost-theme"),"--prepare",str(config),"list"],text=True).splitlines()==order
    # JSON order must not affect cycling.
    profile_path=config/"ghostos/desktop-profiles.json"
    profiles=json.loads(profile_path.read_text())
    profile_path.write_text(json.dumps(dict(reversed(list(profiles.items())))))
    assert cycle("luna-drift")=="luna-drift"
    for _ in range(10):
        assert [cycle("next") for _ in order]==order[1:]+order[:1]
    assert [cycle("prev") for _ in order]==list(reversed(order[1:]))+order[:1]
    assert cycle("random")=="faithful-witness"
    profile_path.write_text(json.dumps(profiles))
    for name,theme in themes.items():
        assert (root/"branding/wallpapers/concepts"/(name+".png")).is_file()
        subprocess.run(["bash",str(root/"tools/ghost-theme"),"--prepare",str(config),name],check=True,stdout=subprocess.DEVNULL)
        assert (config/"ghostos/active-theme").read_text().strip()==name
        wall=subprocess.check_output([str(root/"tools/ghost-wallpaper"),"default-name",name],text=True).strip()
        assert "/concepts/"+wall in (config/"hypr/hyprpaper.conf").read_text()
        assert "/concepts/"+wall in (config/"hypr/hyprlock.conf").read_text()
        b=json.loads((config/"waybar/config.jsonc").read_text())
        assert b["custom/sleep"]["on-click"]=="systemctl suspend"
        assert b["network"]["on-click"]=="ghost-command --network"
        assert b["network"]["on-click-right"]=="nm-connection-editor"
        assert b["network"]["on-click-middle"]=="ghost-eye"
        assert "custom/theme" in b["modules-right"]
        assert b["custom/theme"]["on-click"]=="ghost-theme menu"
        profiles=json.loads((config/"ghostos/desktop-profiles.json").read_text())
        profile=profiles.get(name,profiles["luna-drift"])
        assert b["height"]==profile["height"] and b["position"]==profile["position"]
        assert profile["label"].upper() in b["custom/wordmark"]["format"] or name in profiles
        appearance=json.loads((config/"ghostos/active-appearance.json").read_text())
        assert appearance["label"]==profile["label"]
        if name in profiles:
            assert b["position"]=="top"
            assert b["modules-left"]==["group/presence","custom/wordmark","hyprland/workspaces"]
            assert "clock" in b["modules-center"]
            assert all(x not in b["modules-left"]+b["modules-center"] for x in ("custom/terminal","custom/files","custom/browser"))
        assert (config/"waybar/identities"/((name if name in profiles else "luna-drift")+".png")).is_file()
        assert "Full desktop profile:" in css.read_text()
        assert "/* GhostOS system chrome */" in css.read_text()
        assert b["height"]<=46 and b["modules-center"]==["clock","clock#date"]
        lock=(config/"hypr/hyprlock.conf").read_text()
        assert "Session locked" in lock and "$PAMFAIL" in lock and "Unlock session" in lock
        assert "rgba("+theme["background"][1:].lower()+"f2)" in lock
        dunst=(config/"dunst/dunstrc").read_text()
        assert "corner_radius = 12" in dunst and "font = DejaVu Sans 11" in dunst

        assert b["custom/power"]["on-click"]=="ghost-power"
        kitty=dict(line.split(maxsplit=1) for line in (config/"kitty/ghost-theme.conf").read_text().splitlines() if line.strip())
        rofi=(config/"rofi/ghost-theme.rasi").read_text()
        assert "element selected.normal" in rofi and "element alternate.normal" in rofi
        assert "text-color: inherit" in rofi and theme["surface"] in rofi
        assert kitty["background"]==theme["background"]
        assert kitty["foreground"]==theme["foreground"]
        assert kitty["color13"]==theme["accent"]
        assert kitty["active_tab_background"]==theme["accent"]
        assert contrast(kitty["active_tab_foreground"],kitty["active_tab_background"])>=4.5
        assert all("color"+str(i) in kitty for i in range(16))

        assert contrast(kitty["selection_foreground"],kitty["selection_background"])>=4.5
        assert css.read_text().count("/* BEGIN GHOSTTHEME */")==1 and sentinel in css.read_text()
        subprocess.run(["luac","-p",str(config/"hypr/modules/theme.lua")],check=True)
    subprocess.run(["bash",str(root/"tools/ghost-theme"),"--prepare",str(config),"reset"],check=True,stdout=subprocess.DEVNULL)
    assert (config/"ghostos/active-theme").read_text().strip()=="luna-drift"
    assert not (config/"ghostos/.theme.lock").exists()
assert 'hl.exec_cmd("ghost-theme wallpaper")' in (root/"config/hypr/hyprland.lua").read_text()
assert "swaybg" in (root/"iso/ghostos/packages.x86_64").read_text().splitlines()
print("All six theme configurations and wallpaper assets passed; selected-text contrast >= 4.5:1.")

# Source the prompt in an isolated interactive shell; preserve user hooks.
with tempfile.TemporaryDirectory() as temp:
    env=dict(os.environ,HOME=temp,KITTY_WINDOW_ID="",GHOST_FETCH_SHOWN="1")
    env.pop("PROMPT_COMMAND",None)
    path=str(root/"config/ghostos/terminal.bash")
    command='PROMPT_COMMAND=(":" ); source "$1"; source "$1"; [[ ${#PROMPT_COMMAND[@]} == 2 && ${PROMPT_COMMAND[0]} == __ghost_prompt ]] || exit 1; false; __ghost_prompt; [[ $__ghost_exit == "  exit:1" ]]'
    subprocess.run(["bash","--noprofile","--norc","-ic",command,"bash",path],env=env,cwd=temp,check=True,capture_output=True)
print("Terminal prompt hooks and exit-status fixture passed.")

with tempfile.TemporaryDirectory() as temp:
    env=dict(os.environ,HOME=temp,KITTY_WINDOW_ID="",GHOST_FETCH_SHOWN="1",LC_ALL="C")
    env.pop("PROMPT_COMMAND",None)
    subprocess.run(["git","init","-q","-b","fixture",temp],check=True)
    file=Path(temp)/"package.json";file.write_text("{}")
    subprocess.run(["git","-C",temp,"add","package.json"],check=True)
    command='source "$1"; true; __ghost_prompt; [[ $__ghost_git == *"fixture ~1"* && $__ghost_env == "  node" ]] || exit 1; false; __ghost_prompt; [[ $__ghost_exit == "  exit:1" ]]'
    subprocess.run(["bash","--noprofile","--norc","-ic",command,"bash",str(root/"config/ghostos/terminal.bash")],env=env,cwd=temp,check=True,capture_output=True)
print("HyDE-style project context and Git status fixture passed.")
