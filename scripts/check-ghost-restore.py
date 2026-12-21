#!/usr/bin/env python3
"""Disposable snapshots, tamper rejection and injected write-failure recovery."""
from pathlib import Path
import json
import os
import runpy
import tempfile
from unittest.mock import patch
root=Path(__file__).resolve().parents[1]
m=runpy.run_path(str(root/"tools/ghost-restore"))
err=m["RestoreError"]
def reject(fn,*args):
    try:fn(*args)
    except err:return
    raise AssertionError("Expected refusal")
with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp);config=base/"config";config.mkdir()
    store=base/"restore"
    first=config/"hypr/hyprland.lua";first.parent.mkdir()
    second=config/"kitty/kitty.conf";second.parent.mkdir()
    first.write_text("original");first.chmod(0o644)
    second.write_text("terminal");second.chmod(0o600)
    excluded=config/"ghostos/shell-mode";excluded.parent.mkdir();excluded.write_text("classic")
    secret=config/"secret.txt";secret.write_text("private")
    with m["locked"](store):
        initial=m["capture"](config)
        sid=m["create"](store,initial,"Fixture")
        meta,data=m["verify"](store,sid)
        assert len(data)==2 and meta["label"]=="Fixture"
        assert data["hypr/hyprland.lua"]==(b"original",0o644)
        assert (store/sid/"files/hypr/hyprland.lua").stat().st_mode&0o777==0o600
        assert (store/sid).stat().st_mode&0o777==0o700
        assert not any("shell-mode" in n or "secret" in n for n in data)
        assert m["restore"](config,store,sid)==(None,0)
        first.write_text("changed");first.chmod(0o600)
        second.unlink()
        added=config/"rofi/config.rasi";added.parent.mkdir();added.write_text("new file")
        plan=dict(m["preview"](config,store,sid))
        assert plan=={"hypr/hyprland.lua":"Replace","kitty/kitty.conf":"Create"}
        backup,n=m["restore"](config,store,sid)
        assert n==2 and first.read_text()=="original" and second.read_text()=="terminal"
        assert first.stat().st_mode&0o777==0o644
        assert added.read_text()=="new file" and excluded.read_text()=="classic" and secret.read_text()=="private"
        _,saved=m["verify"](store,backup)
        assert saved["hypr/hyprland.lua"]==(b"changed",0o600) and "kitty/kitty.conf" not in saved
        assert saved["rofi/config.rasi"][0]==b"new file"
        # Simulate a failure after one replacement, but only once.
        first.write_text("edited again");second.write_text("edited terminal")
        current=m["capture"](config)
        real=m["write_file"];failed=False
        def flaky(path,data,mode):
            global failed
            if path==second and not failed:
                failed=True
                raise OSError("injected")
            return real(path,data,mode)
        with patch.dict(m["restore"].__globals__,{"write_file":flaky}):
            reject(m["restore"],config,store,sid)
        assert m["capture"](config)==current
        payload=store/sid/"files/hypr/hyprland.lua"
        payload.write_text("corrupt")
        reject(m["verify"],store,sid)
        reject(m["restore"],config,store,sid)
        assert m["capture"](config)==current
        assert any(r[0]==sid and r[3]=="Invalid" for r in m["listing"](store))
        reject(m["verify"],store,"../escape")
        first.unlink();first.symlink_to(secret)
        reject(m["capture"],config)
        assert secret.read_text()=="private"
assert "ghostos/safe-mode" not in m["FILES"]
assert "ghostos/shell-mode" not in m["FILES"]
assert 'bindcmd("CTRL + ALT + K", "ghost-restore")' in (root/"config/hypr/hyprland.lua").read_text()
assert '("ghost-restore",)' in (root/"tools/ghost-command").read_text()
print("GhostRestore fixtures passed: hashes, modes, preview, pre-restore snapshot, injected failure rollback, tamper and symlink refusal, scope and integration.")

assert {"ghostos/desktop-profiles.json","ghostos/sidebar.py","ghostos/active-appearance.json","quickshell/ghost-sidebar/shell.qml"} <= set(m["FILES"])
assert set(n for n in m["FILES"] if n.startswith("waybar/identities/"))=={f"waybar/identities/{key}{suffix}.png" for key in ['luna-drift', 'faithful-witness', 'lesser-light', 'moonlit-refuge', 'night-of-praise', 'eternal-light'] for suffix in ("","-clock")}

assert "ghostos/sidebar-disabled" in m["FILES"]
