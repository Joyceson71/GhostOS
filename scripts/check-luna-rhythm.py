#!/usr/bin/env python3
"""Exercise isolated Daily Bread, Quiet Mode and Lunar Cycle fixtures."""
from datetime import datetime, date
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

root=Path(__file__).resolve().parents[1]
tool=root/"tools/luna-rhythm"
module=runpy.run_path(str(tool))
assert len({r for r,_ in module["VERSES"]})==len(module["VERSES"])
for hour,theme in module["SLOTS"]:
    assert module["slot"](datetime(2026,12,22,hour,0))[1]==theme
assert module["slot"](datetime(2026,12,22,23,59))[1]=="night-of-praise"

with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp); runtime=base/"runtime";runtime.mkdir(mode=0o700)
    bin=base/"bin";bin.mkdir()
    cfg=base/"config"; state=cfg/"ghostos/rhythm"
    pause=base/"pause";pause.write_text("25")
    theme=base/"theme";theme.write_text("lesser-light")
    log=base/"log"
    for name,script in {
        "dunstctl":'''#!/bin/sh
case "$1" in
get-pause-level) cat "$PAUSE_FILE";;
set-pause-level) [ "${DUNST_FAIL:-0}" = 0 ] || exit 1; printf %s "$2" > "$PAUSE_FILE";;
*) exit 2;;
esac
''',
        "hyprctl":"#!/bin/sh\n[ \"$1\" = version ]\n",
        "ghost-theme":'''#!/bin/sh
if [ "$1" = current ]; then cat "$THEME_FILE"; else
printf '%s\\n' "$1" >> "$THEME_LOG"
printf %s "$1" > "$THEME_FILE"
fi
''',
        "systemctl":'''#!/bin/sh
printf '%s\\n' "$*" >> "$SYSTEM_LOG"
[ "${SYSTEM_FAIL:-0}" = 0 ]
''',
    }.items():
        p=bin/name;p.write_text(script);p.chmod(0o755)
    env=dict(os.environ,PATH=str(bin)+":"+os.environ["PATH"],XDG_RUNTIME_DIR=str(runtime),
        XDG_CONFIG_HOME=str(cfg),WAYLAND_DISPLAY="fixture",HYPRLAND_INSTANCE_SIGNATURE="fixture",
        PAUSE_FILE=str(pause),THEME_FILE=str(theme),THEME_LOG=str(log),SYSTEM_LOG=str(base/"system"))
    def run(*args, expected=0):
        p=subprocess.run([str(tool),*args],env=env,capture_output=True,text=True,timeout=20)
        assert p.returncode==expected,(args,p.stdout,p.stderr)
        return p.stdout.strip()
    b=json.loads(run("bread","json"))
    assert b["translation"]=="KJV" and len(b["text"])>5
    assert run("bread","show").endswith("KJV" + (" (excerpt)" if b["excerpt"] else ""))
    run("bread","translation","NIV",expected=1)
    fixture=base/"niv.json"
    fixture.write_text(json.dumps({b["reference"]:"<b>TEST ONLY – not actual scripture</b>"}))
    run("bread","import-niv",str(fixture))
    run("bread","translation","NIV")
    assert json.loads(run("bread","json"))["translation"]=="NIV"
    escaped=run("bread","lock")
    assert "&lt;b&gt;" in escaped and "<b>" not in escaped
    assert (state/"niv.json").stat().st_mode & 0o777 == 0o600
    run("bread","translation","KJV")
    run("quiet","prayer")
    assert pause.read_text()=="100"
    run("quiet","coding")
    assert json.loads((runtime/"luna-quiet.json").read_text())["previous"]==25
    pause.write_text("0");run("quiet","reapply");assert pause.read_text()=="100"
    run("quiet","off");assert pause.read_text()=="25"
    run("quiet","study");pause.write_text("40");run("quiet","off")
    assert pause.read_text()=="40"
    (runtime/"ghost-void.json").write_text("{}")
    run("quiet","study",expected=1)
    (runtime/"ghost-void.json").unlink()
    # Failed timer activation rolls back the preference.
    env["SYSTEM_FAIL"]="1";run("cycle","on",expected=1);env.pop("SYSTEM_FAIL")
    assert json.loads(run("status"))["cycle"]=="off"
    run("cycle","on");assert json.loads(run("status"))["cycle"]=="on"
    theme.write_text("luna-drift")
    before=theme.read_text();run("cycle","tick");assert theme.read_text()==before
    saved=json.loads((state/"cycle.json").read_text());saved["last"]="old"
    (state/"cycle.json").write_text(json.dumps(saved))
    run("quiet","prayer");run("cycle","tick");assert theme.read_text()==before
    run("quiet","off")
    assert "start --no-block luna-lunar-cycle.service" in (base/"system").read_text()
    run("cycle","tick")
    assert theme.read_text()==module["slot"]()[1]
    run("cycle","off")
    assert json.loads(run("status"))["cycle"]=="off"
    assert not (runtime/"luna-quiet.json").exists()
    assert "enable --now luna-lunar-cycle.timer" in (base/"system").read_text()
    assert "disable --now luna-lunar-cycle.timer" in (base/"system").read_text()

ui=runpy.run_path(str(root/"tools/ghost-command"))
assert ui["center_command"]("quiet","prayer")==["luna-rhythm","quiet","prayer"]
assert ui["center_command"]("cycle","on")==["luna-rhythm","cycle","on"]
assert ui["center_command"]("bread","NIV")==["luna-rhythm","bread","translation","NIV"]
try:ui["center_command"]("quiet","$(bad)")
except ValueError:pass
else:raise AssertionError("Invalid focus mode accepted")
assert "luna-rhythm bread lock" in (root/"config/ghostos/hyprlock-base.conf").read_text()
assert "luna-rhythm cycle start" in (root/"config/hypr/hyprland.lua").read_text()
print("PASS: local scripture, import/escaping, reversible Quiet Mode, opt-in scheduled themes, manual overrides and UI actions")
