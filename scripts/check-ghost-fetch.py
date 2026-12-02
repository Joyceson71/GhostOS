#!/usr/bin/env python3
"""Verify image selection and terminal fallback with isolated command fixtures."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="ghost-fetch-") as tmp:
    base = Path(tmp)
    config = base / "config/ghostos"
    library = base / "data/ghostos/wallpapers/hyde"
    bin_dir = base / "bin"
    for d in (config, library, bin_dir):
        d.mkdir(parents=True)
    wall = library / "tokyo-pink.png"
    wall.write_bytes(b"fixture")
    (config / "wallpaper-override").write_text(wall.name + "\n")
    for name, body in {
        "fastfetch": '#!/bin/bash\npython3 -c \'import json,sys;print(json.dumps(sys.argv[1:]))\' "$@"\n',
        "tput": '#!/bin/bash\nprintf "%s\\n" "$TEST_COLS"\n',
    }.items():
        p = bin_dir / name
        p.write_text(body)
        p.chmod(0o755)
    env = dict(os.environ, PATH=str(bin_dir) + ":" + os.environ["PATH"],
               XDG_CONFIG_HOME=str(base / "config"), XDG_DATA_HOME=str(base / "data"),
               TERM="xterm-kitty", KITTY_WINDOW_ID="1", TEST_COLS="120")
    env.pop("SSH_CONNECTION", None)
    fetch = ["bash", str(root / "tools/ghost-fetch")]
    def run(tty=True, **overrides):
        e = dict(env, **overrides)
        args = ["script", "-qec", shlex.join(fetch), "/dev/null"] if tty else fetch
        return json.loads(subprocess.check_output(args, env=e, text=True).strip())
    args = run()
    assert args == ["--logo", str(wall), "--logo-type", "kitty-direct", "--logo-width", "36"], args
    assert run(TEST_COLS="70")[-1] == "18"
    assert run(TEST_COLS="50") == []
    assert run(tty=False) == []
    assert run(SSH_CONNECTION="fixture") == []
    assert run(TERM="xterm-256color") == []
    assert run(KITTY_WINDOW_ID="") == []
    assert json.loads(subprocess.check_output(fetch+["--logo-type","none"],env=env,text=True)) == ["--logo-type","none"]
print("GhostFetch graphics selection and fallback fixtures passed.")
