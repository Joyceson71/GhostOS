#!/usr/bin/env python3
"""Verify image selection and terminal fallback with isolated command fixtures."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
from PIL import Image

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="ghost-fetch-") as tmp:
    base = Path(tmp)
    config = base / "config/ghostos"
    library = base / "data/ghostos/wallpapers/hyde"
    bin_dir = base / "bin"
    for d in (config, library, bin_dir):
        d.mkdir(parents=True)
    wall = root / "branding/wallpapers/concepts/faithful-witness.png"
    (config / "wallpaper-override").write_text(wall.name + "\n")
    for name, body in {
        "fastfetch": '#!/bin/bash\npython3 -c \'import json,sys;print(json.dumps(sys.argv[1:]))\' "$@"\n',
        "tput": '#!/bin/bash\nprintf "%s\\n" "$TEST_COLS"\n',
    }.items():
        p = bin_dir / name
        p.write_text(body)
        p.chmod(0o755)
    env = dict(os.environ, PATH=str(bin_dir) + ":" + os.environ["PATH"],
               XDG_CONFIG_HOME=str(base / "config"), XDG_DATA_HOME=str(base / "data"), XDG_CACHE_HOME=str(base / "cache"),
               TERM="xterm-kitty", KITTY_WINDOW_ID="1", TEST_COLS="120")
    env.pop("SSH_CONNECTION", None)
    env.pop("HYPRLAND_INSTANCE_SIGNATURE",None)
    fetch = ["bash", str(root / "tools/ghost-fetch")]
    def run(tty=True, **overrides):
        e = dict(env, **overrides)
        args = ["script", "-qec", shlex.join(fetch), "/dev/null"] if tty else fetch
        return json.loads(subprocess.check_output(args, env=e, text=True).strip())
    args = run()
    assert args[0]=="--logo" and args[2:]==["--logo-type","kitty-direct","--logo-width","30"], args
    thumb=Path(args[1])
    assert thumb!=wall and thumb.is_relative_to(base/"cache")
    with Image.open(thumb) as im:
        assert im.size==(640,640)
    stamp=thumb.stat().st_mtime_ns
    assert run()[1]==str(thumb) and thumb.stat().st_mtime_ns==stamp
    assert run(TEST_COLS="70")[-1] == "18"
    assert run(TEST_COLS="50") == []
    # Simulate a newly mapped Kitty window growing from 62 to 130 columns.
    counter=base/"size-count"
    tput=bin_dir/"tput"
    original=tput.read_text()
    tput.write_text('#!/bin/bash\nif [[ -e "$TEST_COUNTER" ]]; then echo 130; else touch "$TEST_COUNTER"; echo 62; fi\n')
    assert run(GHOST_FETCH_STARTUP="1",TEST_COUNTER=str(counter))[-1]=="30"
    counter.unlink()
    assert run(GHOST_FETCH_STARTUP="0",TEST_COUNTER=str(counter))==[]
    tput.write_text(original)
    assert run(TEST_COLS="50",GHOST_FETCH_STARTUP="1")==[]

    # Text-only output must not query terminal size.
    tput.write_text('#!/bin/bash\ntouch "$TEST_COUNTER"\necho 120\n')
    counter.unlink(missing_ok=True)
    assert run(tty=False,TEST_COUNTER=str(counter)) == []
    assert run(SSH_CONNECTION="fixture",TEST_COUNTER=str(counter)) == []
    assert run(TERM="xterm-256color",TEST_COUNTER=str(counter)) == []
    assert not counter.exists()
    tput.write_text(original)
    assert run(tty=False) == []
    assert run(SSH_CONNECTION="fixture") == []
    assert run(TERM="xterm-256color") == []
    assert run(KITTY_WINDOW_ID="") == []
    assert json.loads(subprocess.check_output(fetch+["--logo-type","none"],env=env,text=True)) == ["--logo-type","none"]
print("GhostFetch graphics selection and fallback fixtures passed.")

# Test automatic startup using a pseudo-terminal and a harmless fetch stub.
with tempfile.TemporaryDirectory(prefix="ghost-fetch-startup-") as tmp:
    base=Path(tmp);stub=base/"ghost-fetch"
    stub.write_text('#!/bin/sh\nprintf "FETCH_FIXTURE\\n"\n');stub.chmod(0o755)
    env=dict(os.environ,HOME=tmp,PATH=tmp+":"+os.environ["PATH"],
             KITTY_WINDOW_ID="1",TERM="xterm-kitty",GHOST_FETCH_SHOWN="1")
    for key in ("SSH_CONNECTION","GHOST_TERMINAL_FETCH","__ghost_fetch_shell_pid"):
        env.pop(key,None)
    path=shlex.quote(str(root/"config/ghostos/terminal.bash"))
    def startup(**overrides):
        command="source "+path+"; source "+path
        shell=shlex.join(["bash","--noprofile","--norc","-ic",command])
        return subprocess.check_output(["script","-qec",shell,"/dev/null"],env=dict(env,**overrides),text=True)
    assert startup().count("FETCH_FIXTURE")==1
    assert "FETCH_FIXTURE" not in startup(GHOST_TERMINAL_FETCH="0")
    assert "FETCH_FIXTURE" not in startup(SSH_CONNECTION="fixture")
    assert "FETCH_FIXTURE" not in startup(KITTY_WINDOW_ID="")
print("Fastfetch automatic startup and duplicate prevention passed.")
