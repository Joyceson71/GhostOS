#!/usr/bin/env python3
"""Test wallpaper selection and resolution without a live Wayland session."""
import os
from pathlib import Path
import subprocess
import tempfile
root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    env = dict(os.environ, XDG_CONFIG_HOME=str(base / "config"), XDG_DATA_HOME=str(base / "data"))
    env.pop("WAYLAND_DISPLAY", None)
    env.pop("XDG_RUNTIME_DIR", None)
    def run(*args, expected=0):
        r = subprocess.run(["bash", str(root / "tools/ghost-wallpaper"), *args], env=env, text=True, capture_output=True)
        assert r.returncode == expected, r.stdout + r.stderr
        return r.stdout.strip()
    library = base / "data/ghostos/wallpapers/hyde"
    library.mkdir(parents=True)
    wall = library / "tokyo-pink.png"
    wall.write_bytes(b"fixture")
    assert run("list") == wall.name
    run("resolve", expected=1)
    run("set", wall.name)
    assert run("resolve") == str(wall)
    run("set", "../unknown", expected=1)
    assert run("resolve") == str(wall)
    wall.unlink()
    run("resolve", expected=1)
print("GhostWallpaper selection fixtures passed.")

