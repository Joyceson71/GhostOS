#!/usr/bin/env python3
"""Check user motion preference, reload requests and Lua application with fixtures."""
import os
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
control = root / "tools/ghost-control"
motion = root / "config/hypr/modules/motion.lua"
with tempfile.TemporaryDirectory(prefix="ghostos-control-") as tmp:
    base = Path(tmp)
    env = dict(os.environ, XDG_CONFIG_HOME=str(base / "config"))
    env.pop("HYPRLAND_INSTANCE_SIGNATURE", None)
    env.pop("WAYLAND_DISPLAY", None)

    def run(*args, expected=0):
        result = subprocess.run(["bash", str(control), *args], env=env, text=True, capture_output=True)
        assert result.returncode == expected, result.stdout + result.stderr
        return result.stdout

    def lua_state(inactive_opacity=0.94):
        script = """
hl = {
    config = function(config)
        assert(config.decoration.active_opacity == 1.0)
        assert(config.decoration.inactive_opacity == tonumber(arg[2]))
        assert(config.decoration.shadow.enabled == false)
        assert(config.decoration.blur.enabled == false)
        print(config.animations.enabled)
    end,
    curve = function() end,
    animation = function() end
}
dofile(arg[1])
"""
        fixture = base / "fixture.lua"
        fixture.write_text(script)
        return subprocess.check_output(["lua", str(fixture), str(motion), str(inactive_opacity)], env=env, text=True).strip()

    pref = base / "config/ghostos/performance-mode"
    assert "balanced" in run("status")
    assert lua_state() == "true"
    run("performance", "lightweight")
    assert pref.read_text() == "lightweight\n"
    assert (pref.parent/"performance-effective").read_text()=="lightweight\n"
    assert pref.stat().st_mode & 0o777 == 0o600
    assert lua_state(1.0) == "false"
    run("motion","on")
    assert lua_state(1.0)=="true"
    assert run("motion").strip()=="on"
    run("motion","off")
    assert lua_state(1.0)=="false"
    run("motion","invalid",expected=2)
    run("motion","auto")
    assert lua_state(1.0)=="false"
    run("performance", "invalid", expected=2)
    assert pref.read_text() == "lightweight\n"
    run("performance", "balanced")
    assert (pref.parent/"performance-effective").read_text()=="balanced\n"
    assert lua_state() == "true"
    pref.write_text("invalid\n")
    assert "balanced" in run("status")
    assert lua_state() == "true"

    # Test an active session without talking to the actual compositor.
    bin_dir = base / "bin"
    bin_dir.mkdir()
    stub = bin_dir / "hyprctl"
    stub.write_text('#!/bin/bash\nif [[ "$1" == reload ]]; then printf "%s\\n" "$*" > "$RELOAD_LOG"; echo ok; elif [[ "$1" == configerrors && "${FAIL_RELOAD:-0}" == 1 ]]; then echo "fixture config error"; fi\n')
    stub.chmod(0o755)
    env.update(PATH=str(bin_dir) + ":" + env["PATH"], HYPRLAND_INSTANCE_SIGNATURE="fixture",
               RELOAD_LOG=str(base / "reload.log"))
    run("performance", "lightweight")
    assert (base / "reload.log").read_text() == "reload\n"
    env["FAIL_RELOAD"]="1"
    run("performance","balanced",expected=1)
    assert pref.read_text()=="lightweight\n"
    del env["FAIL_RELOAD"]
print("GhostControl motion fixtures passed (no live compositor changed).")

