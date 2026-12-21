#!/usr/bin/env python3
"""Stage a GhostTheme update, replace files atomically, and roll back on error."""
import json
import os
from pathlib import Path
import shutil
import signal
import stat
import subprocess
import sys
import tempfile

# The active-theme marker is published last. Do not copy unrelated user files.
OUTPUTS = (
    "kitty/ghost-theme.conf", "kitty/kitty.conf",
    "rofi/ghost-theme.rasi", "rofi/config.rasi",
    "waybar/ghost-theme.css", "waybar/style.css", "waybar/config.jsonc",
    "dunst/dunstrc", "hypr/modules/theme.lua", "hypr/hyprpaper.conf",
    "hypr/hyprlock.conf", "gtk-3.0/ghost-colors.css", "gtk-3.0/gtk.css",
    "gtk-4.0/ghost-colors.css", "gtk-4.0/gtk.css", "kdeglobals",
    "ghostos/wallpaper-palette.json", "ghostos/active-appearance.json",
    "ghostos/active-theme",
)
INPUTS = tuple("ghostos/" + name for name in (
    "themes.json", "desktop-profiles.json", "desktop-profile.py",
    "waybar-base.json", "hyprlock-base.conf",
))

def snapshot(root, name):
    path = root / name
    for parent in (path, *path.parents):
        if parent == root:
            break
        if parent.is_symlink():
            raise ValueError(f"Refusing symlink in theme path: {parent}")
    if not path.exists():
        return None
    if not path.is_file():
        raise ValueError(f"Not a regular theme file: {path}")
    return path.read_bytes(), stat.S_IMODE(path.stat().st_mode)

def publish(path, value):
    if value is None:
        path.unlink(missing_ok=True)
        return
    data, mode = value
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".ghost-theme-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fchmod(f.fileno(), mode)
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)

def transaction(root, tool, theme, wall, prepare, auto_image=""):
    before = {name: snapshot(root, name) for name in OUTPUTS}
    old = before["ghostos/active-theme"]
    old_theme = old[0].decode().strip() if old else "luna-drift"
    changed = []
    with tempfile.TemporaryDirectory(prefix=".ghost-theme-stage-", dir=root) as temp:
        stage = Path(temp)
        for name in INPUTS + OUTPUTS:
            value = snapshot(root, name)
            if value is not None:
                publish(stage / name, value)
        # Only used for existence checks in desktop-profile.py.
        art = root / "waybar/reference-art"
        if art.is_dir():
            (stage / "waybar").mkdir(exist_ok=True)
            (stage / "waybar/reference-art").symlink_to(art, target_is_directory=True)
        env = dict(os.environ, GHOST_THEME_GENERATE="1", GHOST_THEME_STAGE_WALL=wall,
                   PYTHONDONTWRITEBYTECODE="1")
        command = [tool, "--prepare", str(stage), "auto", auto_image] if auto_image else [
            tool, "--prepare", str(stage), theme]
        subprocess.run(command, env=env, check=True)
        after = {name: snapshot(stage, name) for name in OUTPUTS}
        for name in ("waybar/config.jsonc", "ghostos/active-appearance.json"):
            if after[name] is not None:
                json.loads(after[name][0])
        subprocess.run(["luac", "-p", str(stage/"hypr/modules/theme.lua")], check=True)
        if any(snapshot(root, name) != before[name] for name in OUTPUTS):
            raise RuntimeError("Theme files changed during staging")
        try:
            for name in OUTPUTS:
                value = after[name]
                if value != before[name]:
                    # Preserve the user's existing file permissions.
                    if value is not None and before[name] is not None:
                        value = (value[0], before[name][1])
                    changed.append(name)
                    publish(root / name, value)
            if not prepare:
                subprocess.run([tool, "--refresh", theme, wall], check=True)
        except BaseException:
            for name in reversed(changed):
                publish(root / name, before[name])
            if not prepare:
                subprocess.run([tool, "--refresh", old_theme], check=False)
            raise

def interrupt(signum, frame):
    raise InterruptedError("Theme update interrupted")

if __name__ == "__main__":
    try:
        signal.signal(signal.SIGTERM, interrupt)
        root, tool, theme, wall, prepare, *auto = sys.argv[1:]
        transaction(Path(root), tool, theme, wall, prepare == "1", auto[0] if auto else "")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"Theme update failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
