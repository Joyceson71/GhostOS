#!/usr/bin/env python3
"""Offline fixtures for GhostEye's read-only collection and integration."""
import configparser
import json
from pathlib import Path
import runpy
import subprocess
import sys
from unittest.mock import patch
root=Path(__file__).resolve().parents[1]
m=runpy.run_path(str(root/"tools/ghost-eye"))
data=m["parse_sockets"]('''tcp ESTAB 0 0 127.0.0.1:4000 127.0.0.1:443 users:(("browser",pid=12,fd=8),("browser",pid=13,fd=9))
tcp LISTEN 0 128 [::]:22 [::]:*
udp UNCONN 0 0 0.0.0.0:5353 0.0.0.0:* users:(("dns",pid=14,fd=5))
udp ESTAB 0 0 [::1]:5000 [::1]:53 users:(("dns",pid=14,fd=7))
invalid
''')
assert len(data)==4
assert data[0]["owners"]==[("browser",12),("browser",13)]
assert data[1]["listening"] and data[1]["owners"]==[]
assert data[2]["listening"] and not data[3]["listening"]
assert data[3]["peer"]=="[::1]:53"
assert m["owner_counts"](data)=={"browser":1,"Unknown / not permitted":1,"dns":2}
assert m["rates"]((10,20),(110,220),2)==(50,100)
assert m["rates"]((10,20),(1,2),2) is None
assert m["rates"](None,(1,2),1) is None
assert m["rates"]((0,0),(1,2),0) is None
assert m["rates"]((1,2),(1,2),2)==(0,0)
assert m["size"](1024)=="1.0 KiB"
assert m["size"](0)=="0 B"
# Verify unavailable command data remains explicitly unavailable.
with patch("subprocess.check_output",side_effect=subprocess.TimeoutExpired("fixture",3)):
    snap=m["snapshot"]()
    assert snap["sockets"] is None and snap["errors"]
bar=json.loads((root/"config/waybar/config.jsonc").read_text())
assert bar["network"]["on-click-middle"]=="ghost-eye"
assert 'bindcmd("CTRL + ALT + E", "ghost-eye")' in (root/"config/hypr/hyprland.lua").read_text()
assert 'cmd: ["ghost-eye"]' in (root/"config/quickshell/ghostos/shell.qml").read_text()
entry=configparser.ConfigParser()
entry.read(root/"installer/desktop/ghostos-eye.desktop")
assert entry["Desktop Entry"]["Exec"]=="ghost-eye"
packages=(root/"iso/ghostos/packages.x86_64").read_text().splitlines()
assert all(p in packages for p in ("gtk3","python-gobject","python-cairo","iproute2"))
print("GhostEye fixtures passed: IPv4/IPv6 sockets, ownership, UDP classification, counter rates/reset, unavailable sources and integration.")

from unittest.mock import Mock
window=Mock()
window.get_mapped.return_value=True
window.is_active.return_value=True
assert m["foreground"](window)
window.is_active.return_value=False
assert not m["foreground"](window)
window.is_active.return_value=True
window.get_mapped.return_value=False
assert not m["foreground"](window)
assert not m["foreground"](None)
print("GhostEye focus and mapped-window guards passed.")
