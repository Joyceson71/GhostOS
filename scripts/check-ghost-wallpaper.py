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
    others = ["tokyo-cat-lofi-cafe.jpg", "tokyo-lucy-neon.jpg",
              "tokyo-lowpoly-street.png", "synth-beach.jpg", "synth-palm-trees.jpg"]
    for name in others:
        (library / name).write_bytes(b"fixture")
    assert set(run("list").splitlines()) == {wall.name, *others}
    run("resolve", expected=1)
    for name in others:
        run("set", name)
        assert run("resolve") == str(library / name)
    run("set", wall.name)
    assert run("resolve") == str(wall)
    run("set", "../unknown", expected=1)
    assert run("resolve") == str(wall)
    # Simulate the picker choosing an early entry in the full library.
    bin_dir = base / "bin"
    bin_dir.mkdir()
    rofi = bin_dir / "rofi"
    rofi.write_text('#!/bin/bash\ncat >/dev/null\nprintf "%s\\n" tokyo-cat-lofi-cafe.jpg\n')
    rofi.chmod(0o755)
    env["PATH"] = str(bin_dir) + ":" + env["PATH"]
    run("menu")
    assert run("resolve") == str(library / others[0])
    run("set", wall.name)
    for _ in range(20):
        before = run("resolve")
        run("random")
        after = run("resolve")
        assert before != after, (before, after)
        assert Path(after).is_file()
    for name in others:
        (library / name).unlink()
    run("set", wall.name)
    run("random")
    assert run("resolve") == str(wall)
    wall.unlink()
    run("random", expected=1)
    run("resolve", expected=1)
print("GhostWallpaper selection fixtures passed.")

