#!/usr/bin/env python3
"""Source checks for the optional GhostPresence shell and its read-only telemetry."""
import json
import runpy
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
shell = root/"config/quickshell/ghostos"
source = (shell/"shell.qml").read_text()
assert (shell/"ghost-logo.png").read_bytes() == (root/"config/waybar/ghost-logo.png").read_bytes()
assert (shell/"ghost-logo.png").read_bytes() != (root/"branding/identity/logo.png").read_bytes()
assert 'text: "COMMAND INTERFACE"' in source
assert 'width: 141; height: 42; radius: 3' in source
assert 'model: shell.actions' in source and 'Math.cos((-90+index' not in source

assert "mask: Region" in source
assert 'implicitHeight: shell.tallSurface ? 386 : 60' in source
for panel,loader in (("launcher","launcherContent"),("workspaces","workspaceContent"),("control","controlContent")):
    assert f"id: {loader}" in source
    assert f'active: shell.openPanel === "{panel}"' in source
assert 'if (!shell.brightnessDragging)' in source
assert 'sourceSize.width: 144; sourceSize.height: 144; cache: false' in source
assert 'sourceSize.width: 64; sourceSize.height: 64' in source

for name in ("launcher", "workspace", "controls"):
    assert "Region { item: "+name+" }" in source
assert "Hyprland.workspaces.values" in source and "card.modelData.activate()" in source
assert "Mpris.players.values" in source and "PwObjectTracker" in source
assert 'running: shell.openPanel === "control"' in source
assert "property bool keepAwake: false" in source
assert "IdleInhibitor { window: stage; enabled: shell.keepAwake && !shell.voidActive }" in source
assert 'function refreshTheme()' in source and 'previewTimer.restart()' in source
assert '"no active media player"' in source
assert "VeilSlider" in source and (shell/"VeilSlider.qml").is_file()
assert "qs ipc -c ghostos call presence refreshTheme" in (root/"tools/ghost-theme").read_text()
hypr = (root/"config/hypr/hyprland.lua").read_text()
assert 'SUPER + SHIFT + B' in hypr and 'ghost-shell fallback' in hypr
assert 'SUPER + ALT + N' in hypr and 'ghost-shell normal' in hypr
assert 'ALT + SHIFT + W' in hypr
assert 'hl.env("PATH", userBin .. ":" .. sessionPath)' in hypr
values = runpy.run_path(str(shell/"telemetry.py"))["snapshot"]()
assert values["cpuTotal"] >= values["cpuIdle"] >= 0
assert -1 <= values["ram"] <= 100
assert 0 <= values["disk"] <= 100
assert -1 <= values["brightness"] <= 100
assert json.loads(subprocess.check_output([sys.executable,str(shell/"telemetry.py")],text=True)).keys() == values.keys()
print("GhostPresence source, masked regions, native controls, recovery bindings and telemetry passed.")
