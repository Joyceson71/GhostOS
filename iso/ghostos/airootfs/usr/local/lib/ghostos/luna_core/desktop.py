"""Explicit desktop operations; no inference or arbitrary commands."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

# Fixed executable/argument pairs. Never consume desktop Exec strings or
# user/model-supplied argv. PATH is the user's existing desktop environment.
APPS={
    "firefox":("Firefox",("firefox",)),
    "terminal":("Kitty terminal",("kitty",)),
    "files":("Dolphin file manager",("dolphin",)),
    "code":("Visual Studio Code",("code",)),
    "monitor":("System monitor",("kitty","btop")),
    "audio":("Audio settings",("pavucontrol",)),
    "settings":("GhostCenter",("ghost-control",)),
}
ADDRESS=re.compile(r"0x[0-9a-fA-F]{1,32}\Z")
def apps():
    return [{"id":key,"name":name,"installed":all(shutil.which(x) for x in (argv if key=="monitor" else argv[:1]))} for key,(name,argv) in APPS.items()]

def command(argv):
    try:
        result=subprocess.run(argv,capture_output=True,text=True,timeout=3)
    except (OSError,subprocess.SubprocessError,UnicodeError) as exc:
        raise ValueError("Desktop compositor unavailable; run from your Hyprland session") from exc
    if result.returncode or len(result.stdout)>1024*1024:raise ValueError("Desktop query failed or exceeded limit")
    return result.stdout

def clients(run=command):
    try:rows=json.loads(run(["hyprctl","-j","clients"]))
    except (ValueError,TypeError) as exc:raise ValueError("Could not read Hyprland windows") from exc
    if not isinstance(rows,list):raise ValueError("Unexpected compositor response")
    return rows

def windows(run=command):
    result=[]
    for row in clients(run):
        if not isinstance(row,dict) or row.get("mapped") is not True:continue
        address=row.get("address")
        if not isinstance(address,str) or not ADDRESS.fullmatch(address):continue
        workspace=row.get("workspace")
        if not isinstance(workspace,dict):workspace={}
        # Titles can expose document names or web content: never collect.
        cls=row.get("class")
        if not isinstance(cls,str):cls=""
        cls="".join(c for c in cls if c.isprintable())[:80]
        result.append({"address":address,"application":cls or "unknown",
                       "workspace":workspace.get("id") if type(workspace.get("id")) is int else None,
                       "minimized":workspace.get("name")=="special:ghostos-minimized"})
        if len(result)>=100:break
    return result

def launch(key,spawn=subprocess.Popen):
    if key not in APPS:raise ValueError("Unknown app; run luna apps for allowed IDs")
    if not next(row["installed"] for row in apps() if row["id"]==key):raise ValueError("Approved application is not installed")
    _,argv=APPS[key]
    # Launch only in the current desktop environment, never start a shell.
    if not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):raise ValueError("Run inside your desktop session")
    proc=spawn(list(argv),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
    return {"status":"launch_requested","app":key,"note":"Application startup requested; window creation not verified."}

def focus(address,run=command,pause=time.sleep):
    if not isinstance(address,str) or not ADDRESS.fullmatch(address):raise ValueError("Invalid window address; run luna windows")
    selected=next((row for row in windows(run) if row["address"]==address),None)
    if selected is None:raise ValueError("Window no longer available")
    if selected["minimized"]:raise ValueError("Restore minimized windows using GhostCommand first")
    # Fixed Lua expression with a strictly validated hexadecimal address.
    code='local w=hl.get_window("address:'+address+'"); if w then hl.dispatch(hl.dsp.focus({window=w})) end'
    run(["hyprctl","eval",code])
    for _ in range(5):
        try:active=json.loads(run(["hyprctl","-j","activewindow"]))
        except (ValueError,TypeError):active={}
        if isinstance(active,dict) and active.get("address")==address:return {"status":"focused","address":address}
        pause(.1)
    return {"status":"focus_requested","address":address,"note":"Active window could not be confirmed"}
