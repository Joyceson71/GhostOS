#!/usr/bin/env python3
"""Offline search and launch fixtures, without opening real applications."""
from pathlib import Path
import json
import runpy
import tempfile
from unittest.mock import patch
root=Path(__file__).resolve().parents[1]
m=runpy.run_path(str(root/"tools/ghost-command"))
R=m["Result"]
rows=[R("tool","GhostEye","Network monitor",("ghost-eye",)),
      R("setting","Network settings","Wi-Fi",("nm-connection-editor",)),
      R("app","Firefox","Browser","fixture"),
      R("window","Firefox","Workspace 2","0x1")]
assert m["match"](rows,"")==rows[:2]
assert m["match"](rows,"app:fire")==[rows[2]]
assert m["match"](rows,"WIN:fire")==[rows[3]]
assert m["match"](rows,"set: wifi")==[]
assert m["match"](rows,"set: wi-fi")==[rows[1]]
assert m["match"](rows,"cmd: network")==[rows[0]]
assert m["match"](rows,"file: firefox")==[]
assert m["match"](rows,"GhostEye")[0]==rows[0]
assert m["query_parts"]("file: Report")==("file","report")
assert m["window_rows"]([{"address":"not-valid","mapped":True}])==[]
windows=m["window_rows"]([{"address":"0x123","mapped":True,"title":"A\nB","workspace":{"name":"1"}},
                         {"address":"0x124","mapped":False,"title":"hidden"}])
assert len(windows)==1 and windows[0].name=="A B"
with tempfile.TemporaryDirectory() as t:
    base=Path(t); inside=base/"Documents";inside.mkdir()
    for name in ("report.pdf","report.desktop","report.sh",".report.pdf","report-executable"):
        (inside/name).write_text("fixture")
    (inside/"report-executable").chmod(0o755)
    (inside/".hidden").mkdir();(inside/".hidden/report-secret.pdf").write_text("fixture")
    (inside/"node_modules").mkdir();(inside/"node_modules/report-package.pdf").write_text("fixture")
    (base/"report-outside.pdf").write_text("fixture")
    (inside/"report-link.pdf").symlink_to(base/"report-outside.pdf")
    (inside/"linked-dir").symlink_to(base,target_is_directory=True)
    (inside/"sub").mkdir();(inside/"sub/report-notes.txt").write_text("fixture")
    found,partial=m["scan_files"]([inside],"report",budget=5)
    assert {r.name for r in found}=={"report.pdf","report-notes.txt"} and not partial
    assert m["scan_files"]([inside],"r")==([],False)
    assert m["scan_files"]([inside],"report",stop=lambda:True)==([],True)
    assert m["scan_files"]([inside],"report",maximum=1)[1]
    with patch("subprocess.Popen") as call:
        m["execute"](rows[0],None)
        assert call.call_args.args[0]==["ghost-eye"]
        try:m["execute"](R("tool","bad","","echo arbitrary"),None)
        except ValueError:pass
        else:raise AssertionError("Arbitrary command accepted")
    for bad in ("report.desktop","report-executable","report-link.pdf"):
        try:m["execute"](R("file",bad,"",str(inside/bad)),None)
        except RuntimeError:pass
        else:raise AssertionError("Unsafe file accepted")
with patch("subprocess.Popen") as call:
    m["execute"](windows[0],None)
    assert call.call_args.args[0][:2]==["hyprctl","eval"]
    assert "address:0x123" in call.call_args.args[0][2] and "special:ghostos-minimized" in call.call_args.args[0][2]
assert 'bindcmd("SUPER + SHIFT + D", "ghost-command")' in (root/"config/hypr/hyprland.lua").read_text()
assert (root/"config/quickshell/ghostos/shell.qml").read_text().count('["ghost-command"]')==2
assert json.loads((root/"config/waybar/config.jsonc").read_text())["image#ghost"]["on-click"]=="ghost-command"
print("GhostCommand fixtures passed: typed providers, ranking, bounded search, hidden/link/executable exclusion, launch allowlist, window validation and integration.")

# GhostCenter uses validated, non-shell commands, with no settings writes on read.
assert m["center_command"]("volume",50)==["wpctl","set-volume","@DEFAULT_AUDIO_SINK@","50%"]
assert m["center_command"]("brightness",5)==["brightnessctl","-c","backlight","set","5%"]
assert m["center_command"]("performance","lightweight")==["ghost-control","performance","lightweight"]
for key,value in (("volume",101),("brightness",0),("power","invalid"),("motion","; command"),("unknown",1)):
    try:m["center_command"](key,value)
    except ValueError:pass
    else:raise AssertionError("Invalid setting accepted")
assert "GhostCenter" in (root/"config/hypr/hyprland.lua").read_text()
print("GhostCenter settings allowlist passed.")

# Exercise the state reader without contacting hardware or writing settings.
from subprocess import CompletedProcess
rhythm_fixture = {
    "quiet": "coding", "cycle": "on", "bread": "NIV",
    "scheduled_theme": "night-of-praise", "pause_level": 100,
    "verse": {
        "date": "2026-12-22", "reference": "John 1:5",
        "text": "And the light shineth in darkness;",
        "translation": "KJV", "requested": "NIV", "excerpt": True, "niv_count": 1,
    },
}
responses={
    ("wpctl","get-volume","@DEFAULT_AUDIO_SINK@"):"Volume: 0.45 [MUTED]",
    ("brightnessctl","-m","-c","backlight"):"panel,backlight,20,20%,100",
    ("powerprofilesctl","get"):"balanced",
    ("powerprofilesctl","list"):"* balanced:\n  power-saver:",
    ("ghost-control","status"):"Motion profile: auto (effective: lightweight)",
    ("ghost-control","motion"):"off",
    ("nmcli","-t","-f","STATE","general"):"connected",
    ("luna-rhythm","status"):json.dumps(rhythm_fixture),
}
def read_fixture(args,**kwargs):
    assert args in responses, args
    return CompletedProcess(args,0,responses[args],"")
with patch("subprocess.run",side_effect=read_fixture):
    state=m["center_read"]()
    assert state["volume"]==45 and state["muted"] and state["brightness"]==20
    assert state["powers"]==["balanced","power-saver"]
    assert state["effective"]=="lightweight" and state["motion"]=="off"
    assert all(state[key] == value for key, value in rhythm_fixture.items())
# One invalid provider response must not disable the other controls.
for invalid in ("not-json", "[]", "null"):
    with patch.dict(responses, {("luna-rhythm","status"): invalid}), patch("subprocess.run", side_effect=read_fixture):
        state=m["center_read"]()
        assert state["volume"]==45 and state["effective"]=="lightweight"
        assert not (rhythm_fixture.keys() & state.keys())
with patch("subprocess.run",side_effect=FileNotFoundError):
    state=m["center_read"]()
    assert "volume" not in state and "brightness" not in state and not state["powers"]
    assert not (rhythm_fixture.keys() & state.keys())
print("GhostCenter read-only state, Luna Rhythm and unavailable-provider fixtures passed.")

assert ("ghost-command","--updates") in {row[3] for row in m["ACTIONS"]}
assert "GhostUpdate" in (root/"config/hypr/hyprland.lua").read_text()

with tempfile.TemporaryDirectory() as t:
    root_supply=Path(t);bat=root_supply/"BAT0";bat.mkdir()
    ac=root_supply/"AC";ac.mkdir()
    for key,value in {"type":"Battery","present":"1","capacity":"60","status":"Discharging","energy_full":"40000000","energy_full_design":"50000000","cycle_count":"120","power_now":"5000000"}.items():
        (bat/key).write_text(value)
    (ac/"type").write_text("Mains");(ac/"online").write_text("0")
    data=m["battery_state"](root_supply)
    assert data=={"batteries":[{"charge":60,"status":"Discharging","health":80.0,"cycles":120,"watts":5.0}],"ac":False}
    (bat/"energy_full_design").write_text("0")
    assert m["battery_state"](root_supply)["batteries"][0]["health"] is None
    (bat/"present").write_text("0")
    assert not m["battery_state"](root_supply)["batteries"]
print("GhostBattery read-only sysfs fixtures passed.")

assert ("ghost-command","--luna") in {row[3] for row in m["ACTIONS"]}
assert 'subprocess.call(["luna","ui"])' in (root/"tools/ghost-command").read_text()
# The initial launcher list no longer depends on application or compositor discovery.
with patch("shutil.which",return_value="/usr/bin/fixture") as which:
    builtins=m["builtin_rows"]()
    assert len(builtins)==len(m["ACTIONS"])
    assert which.call_count==len({row[3][0] for row in m["ACTIONS"]})
with patch("subprocess.check_output",return_value='{"not":"a window list"}'):
    assert m["compositor_rows"]()==[]
with patch("subprocess.check_output",side_effect=FileNotFoundError):
    assert m["compositor_rows"]()==[]
with patch("subprocess.check_output",return_value='[{"address":"0x12","mapped":true,"title":"Fixture"}]'):
    assert m["compositor_rows"]()[0].name=="Fixture"
source=(root/"tools/ghost-command").read_text()
assert source.index('self.win.show_all();self.populate(match(self.rows,""),"Loading apps and windows…")')<source.index('collect(lambda:application_rows(Gio))')
assert 'if not self.win or self.win is not window:return False' in source
assert 'if query_parts(query)[0]!="file":' in source
print("GhostCommand nonblocking provider fixtures passed.")

# Battery saver must not apply on AC or brighten an already dim screen.
from copy import deepcopy
state={"power":"performance","powers":["performance","balanced","power-saver"],
       "brightness":100,"battery":{"ac":False,"batteries":[{}]}}
plan=m["battery_saver_plan"](state)
assert plan==[("power","performance","power-saver"),("brightness",100,50)]
assert m["battery_saver_plan"](dict(state,brightness=30))==[("power","performance","power-saver")]
for ac in (True,None):
    try:m["battery_saver_plan"](dict(state,battery={"ac":ac,"batteries":[{}]}))
    except ValueError:pass
    else:raise AssertionError("Unsafe battery preset accepted")
current=deepcopy(state)
def read():return deepcopy(current)
def write(key,value):current[key]=value
m["battery_saver_transaction"](plan,read,write)
assert current["power"]=="power-saver" and current["brightness"]==50
current["battery"]["ac"]=True
m["battery_saver_transaction"](plan,read,write,restore=True)
assert current["power"]=="performance" and current["brightness"]==100
current=deepcopy(state)
def fail(key,value):
    if key=="brightness":raise OSError("fixture")
    write(key,value)
try:m["battery_saver_transaction"](plan,read,fail)
except ValueError:pass
else:raise AssertionError("Failed setting not detected")
assert current==state
current["brightness"]=80
try:m["battery_saver_transaction"](plan,read,write)
except ValueError:pass
else:raise AssertionError("Stale preview accepted")
assert current["power"]=="performance" and current["brightness"]==80
print("Battery saver fixtures passed: AC refusal, brightness cap, undo, failure rollback, stale preview.")

assert ("ghost-command","--battery") in {row[3] for row in m["ACTIONS"]}

assert ("ghost-command","--lab") in {row[3] for row in m["ACTIONS"]}
assert "Match: False" in m["lab_exercise"]("integrity")
assert "strict-transport-security: MISSING" in m["lab_exercise"]("headers")
assert "Received: GhostLab" in m["lab_exercise"]("socket")
with patch("subprocess.run",return_value=CompletedProcess([],0,"fixture","")) as run:
    assert m["lab_report"]("listeners")=="fixture"
    assert run.call_args.args==(("ss","-lnt"),)
    try:m["lab_report"]("unknown")
    except ValueError:pass
    else:raise AssertionError("Unknown diagnostic accepted")
    assert run.call_count==1
with patch("shutil.which",return_value=None):
    assert all(not ready for _,_,ready in m["lab_inventory"]())
for tier,manifest in (("core","security.txt"),("extra","security-extra.txt")):
    packages=(root/"packages"/manifest).read_text().splitlines()
    assert list(m["LAB_PACKAGES"][tier])==packages
    assert m["lab_install_command"](tier).split()==["sudo","pacman","-Syu","--needed",*packages]
try:m["lab_install_command"]("unknown")
except ValueError:pass
else:raise AssertionError("Unknown package tier accepted")
assert len({name for name,_ in m["LAB_TOOLS"]})==len(m["LAB_TOOLS"])
assert "GhostLab" in (root/"config/hypr/hyprland.lua").read_text()
print("GhostLab fixtures passed: fixed diagnostics, offline practice, optional tools and launcher integration.")

assert ("ghost-command","--notifications") in {row[3] for row in m["ACTIONS"]}
fixture={"data":[[{"id":{"data":1},"summary":{"data":"<b>Plain</b>"},"body":{"data":"https://example.invalid"}}, {"id":{"data":1}},{"id":{"data":"2"}}]]}
rows=m["notification_rows"](fixture)
assert len(rows)==1 and rows[0]["summary"]=="<b>Plain</b>"
assert m["notification_command"]("history-pop",1)==["dunstctl","history-pop","1"]
assert m["notification_command"]("pause",100)==["dunstctl","set-pause-level","100"]
for action,value in (("history-clear",None),("history-rm","1"),("pause",101)):
    try:m["notification_command"](action,value)
    except ValueError:pass
    else:raise AssertionError("Invalid notification action accepted")
print("Notification history and action fixtures passed.")

import configparser
for name,arg in (("notifications","--notifications"),("network","--network"),("battery","--battery"),
                 ("update","--updates"),("luna","--luna"),("lab","--lab")):
    path=root/"installer/desktop"/("ghostos-"+name+".desktop")
    desktop=configparser.ConfigParser(interpolation=None);desktop.read(path)
    assert desktop["Desktop Entry"]["Exec"]=="ghost-command "+arg
    assert desktop["Desktop Entry"]["Terminal"]=="false"
    assert path.read_bytes()==(root/"iso/ghostos/airootfs/usr/share/applications"/path.name).read_bytes()

# Verify that the battery controls are wired to actual methods on Center.
import ast
tree=ast.parse((root/"tools/ghost-command").read_text())
center=next(n for n in ast.walk(tree) if isinstance(n,ast.ClassDef) and n.name=="Center")
picker=next(n for n in ast.walk(tree) if isinstance(n,ast.ClassDef) and n.name=="Picker")
methods=lambda cls:{n.name for n in cls.body if isinstance(n,ast.FunctionDef)}
assert {"change_saver","saver_done","after_apply"} <= methods(center)
assert "change_saver" not in methods(picker)
assert m["center_command"]("transition","off")==["ghost-wallpaper","transition","off"]
assert m["center_command"]("sidebar","off")==["ghost-sidebar","off"]
for key,value in (("transition","bad"),("sidebar","start")):
    try:m["center_command"](key,value)
    except ValueError:pass
    else:raise AssertionError("Invalid preference accepted")
with tempfile.TemporaryDirectory() as tmp,patch("shutil.which",return_value="/usr/bin/fixture"):
    config=Path(tmp)
    assert m["desktop_preferences"](config)=={"transition":"spectral","sidebar":"on"}
    (config/"wallpaper-transition").write_text("off")
    (config/"sidebar-disabled").touch()
    assert m["desktop_preferences"](config)=={"transition":"off","sidebar":"off"}
    (config/"wallpaper-transition").write_text("invalid")
    assert "transition" not in m["desktop_preferences"](config)
with patch("shutil.which",return_value=None):
    assert m["desktop_preferences"]()=={}
print("Central settings preferences and battery handler wiring passed.")

import sys
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(root/"config/ghostos"))
design=runpy.run_path(str(root/"config/ghostos/design.py"))
native=runpy.run_path(str(root/"config/ghostos/native-shell.py"))
for name,palette in json.loads((root/"config/ghostos/themes.json").read_text()).items():
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"appearance.json"
        path.write_text(json.dumps(palette))
        theme=design["tokens"](path)
        css=design["stylesheet"](theme)
        assert theme["accent"] in css and "button:focus" in css and "notebook tab:checked" in css
        path.write_text('{"accent":"invalid"}')
        assert design["tokens"](path)["accent"]==design["DEFAULT"]["accent"]
assert native["workspace_command"](3)==["hyprctl","dispatch",'hl.dsp.focus({ workspace = "3" })']
for bad in (0,11,"1; command"):
    try:native["workspace_command"](bad)
    except ValueError:pass
    else:raise AssertionError("Invalid workspace accepted")
assert native["ACTIONS"]["applications"]==("ghost-command","--overview")
assert 'bindcmd("SUPER + D", "ghost-command --overview")' in (root/"config/hypr/hyprland.lua").read_text()
assert 'bindcmd("SUPER + CTRL + D", "rofi -show drun")' in (root/"config/hypr/hyprland.lua").read_text()
print("Native shell and shared design fixtures passed.")

assert [r.name for r in m["match"]([R("app","Zebra","","z"),R("app","Alpha","","a")],"app:")]==["Alpha","Zebra"]

assert m["shortcut_rows"]([{"key":"UP","modmask":64,"description":"Maximize or restore window"},{"key":"UP","modmask":64},{"key":"X","modmask":64,"mouse":True}])==[("Win + ↑","Maximize or restore window")]
assert m["window_rows"]([{"address":"0x123","mapped":True,"title":"Test","workspace":{"name":"special:ghostos-minimized"}}])[0].detail.startswith("Minimized")
assert ("ghost-command","--windows") in {r[3] for r in m["ACTIONS"]}
assert ("ghost-command","--shortcuts") in {r[3] for r in m["ACTIONS"]}

fixture=[{"address":"0x1","mapped":True,"focusHistoryID":2,"title":"Old","workspace":{"name":"2"}},
         {"address":"0x2","mapped":True,"focusHistoryID":0,"title":"Current","workspace":{"name":"1"}},
         {"address":"0x3","mapped":True,"focusHistoryID":1,"title":"Hidden","workspace":{"name":"special:ghostos-minimized"}},
         {"address":"0x4","mapped":True,"focusHistoryID":1,"title":"Other special","workspace":{"name":"special:other"}}]
ordered=m["alt_tab_rows"](fixture)
assert [row[1] for row in ordered]==["0x2","0x3","0x1"]
assert ordered[1][-1]=="Minimized"
assert m["alt_tab_rows"]([None,{"address":"bad","mapped":True}])==[]
assert 'ghost-command --alt-tab forward' in (root/"config/hypr/hyprland.lua").read_text()
print("Recent-window ordering and minimized-window inclusion passed.")

with tempfile.TemporaryDirectory() as tmp:
    home=Path(tmp)
    (home/"Projects").mkdir()
    project=home/"Projects"/"my app";project.mkdir()
    (project/"package.json").write_text("{}")
    (home/"Projects"/".private").mkdir()
    (home/"Projects"/"linked").symlink_to(project)
    (home/"GhostOS").mkdir()
    found=m["project_rows"](home)
    assert {r.name for r in found}=={"GhostOS","my app"}
    assert m["match"](found,"project: my")[0].target==str(project)
    with patch("shutil.which",return_value="/fixture"):
        assert m["project_command"](str(project),"editor",home)==["code",str(project)]
        assert m["project_command"](str(project),"terminal",home)[-2:]==["--directory",str(project)]
        assert m["project_command"](str(project),"files",home)==["dolphin",str(project)]
        for bad in (str(home),str(home/"Projects"/"linked"),"/etc"):
            try:m["project_command"](bad,"editor",home)
            except ValueError:pass
            else:raise AssertionError("Unregistered path accepted")
assert 'ghost-command --projects' in (root/"config/hypr/hyprland.lua").read_text()
print("Bounded developer project discovery and explicit argv launch fixtures passed.")
