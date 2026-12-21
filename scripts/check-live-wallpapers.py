#!/usr/bin/env python3
"""Validate the cinematic wallpaper inventory and synchronized desktop profile."""
from pathlib import Path
import re
from PIL import Image

root = Path(__file__).resolve().parents[1]
directory = root / "config/quickshell/luna-wallpaper"
themes = {"luna-drift", "faithful-witness", "lesser-light", "moonlit-refuge",
          "night-of-praise", "eternal-light"}
assert {p.stem for p in (directory / "scenes").glob("*.jpg")} == themes
shell = (directory / "shell.qml").read_text()
scene = (directory / "CinematicScene.qml").read_text()
assert set(re.findall(r'^\s*"([\w-]+)": \[', shell, re.M)) == themes
for theme in themes:
    with Image.open(directory / "scenes" / (theme + ".jpg")) as im:
        assert im.format == "JPEG" and im.width >= 1600 and im.height >= 900
        assert abs(im.width / im.height - 16 / 9) < .01
        im.verify()
    assert (root / "branding/wallpapers/concepts" / (theme + ".png")).is_file()
    assert '"' + theme + '"' in scene
assert "ShaderEffect" in scene and "ambient.frag.qsb" in scene
shader = (directory / "ambient.frag").read_text()
assert "vec4 flow(" in shader and "driftingMist(" in shader and "aurora" in shader
assert "function motion()" in shell and "Date.now()" in shell
assert (directory / "ambient.frag.qsb").stat().st_size > 100
assert "Timer" in shell and "transition.running" in shell and "discard()" in shell
iso = root / "iso/ghostos/airootfs/etc/skel/.config/quickshell/luna-wallpaper"
for path in directory.rglob("*"):
    if path.is_file():
        assert (iso / path.relative_to(directory)).read_bytes() == path.read_bytes()
print("PASS: six cinematic scenes, KJV mappings, fallbacks, shader and ISO profile")
