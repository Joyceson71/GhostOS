#!/usr/bin/env python3
"""Isolated shell supervisor test; no access to the running desktop."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as temp:
    base=Path(temp);runtime=base/"runtime";runtime.mkdir(mode=0o700)
    config=base/"config";(config/"ghostos").mkdir(parents=True)
    for name in ("native-shell.py","design.py"):
        (config/"ghostos"/name).write_text("# fixture\n")
    (config/"ghostos/session-process.sh").write_bytes((ROOT/"config/ghostos/session-process.sh").read_bytes())
    scripts=base/"bin";scripts.mkdir()
    tool=base/"ghost-shell"
    tool.write_text((ROOT/"tools/ghost-shell").read_text().replace('[[ -f /etc/ghostos-release ]]','true',1))
    tool.chmod(0o755)
    def fake(name,body):
        p=scripts/name;p.write_text(body);p.chmod(0o755)
    fake("pgrep","#!/bin/sh\nexit 1\n")
    fake("dunst","#!/bin/sh\nexit 0\n")
    fake("waybar","#!"+sys.executable+"\nimport os,time\nwith open(os.environ['EVENTS'],'a') as f:f.write('waybar\\n')\nwhile True:time.sleep(.1)\n")
    fake("python","#!/bin/sh\nif [ \"$1\" = -c ]; then exit 0; fi\nprintf 'native\\n' >> \"$EVENTS\"\nexit 7\n")
    events=base/"events";events.touch()
    env=dict(os.environ,PATH=str(scripts)+":"+os.environ["PATH"],XDG_RUNTIME_DIR=str(runtime),
             XDG_CONFIG_HOME=str(config),XDG_STATE_HOME=str(base/"state"),WAYLAND_DISPLAY="fixture",EVENTS=str(events))
    def wait_for(fn):
        end=time.monotonic()+8
        while time.monotonic()<end:
            if fn():return
            time.sleep(.05)
        raise AssertionError(events.read_text())
    def call(*args):return subprocess.run([str(tool),*args],env=env,check=True,capture_output=True,text=True)
    proc=subprocess.Popen([str(tool),"start"],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        wait_for(lambda:events.read_text().count("waybar")==1)
        call("start")
        assert events.read_text().count("waybar")==1
        call("restart")
        wait_for(lambda:events.read_text().count("waybar")==2)
        call("persist-native")
        wait_for(lambda:"native" in events.read_text() and events.read_text().count("waybar")==3)
        assert "Saved mode: classic" in call("status").stdout
        assert (config/"ghostos/safe-mode").exists()
        assert (config/"ghostos/shell-mode").read_text().strip()=="classic"
        call("fallback")
        wait_for(lambda:events.read_text().count("waybar")==4)
    finally:
        proc.terminate()
        try:proc.wait(timeout=5)
        except subprocess.TimeoutExpired:proc.kill();proc.wait()
    assert not list(runtime.glob("ghost-shell-*.pid"))
print("Shell singleton, restart, failed native trial, Waybar fallback and cleanup passed.")
