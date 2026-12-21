#!/usr/bin/env python3
"""Regression fixtures: failed generation and interrupted publication do not alter prior theme files."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("transaction",ROOT/"config/ghostos/theme-transaction.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
tool=str(ROOT/"tools/ghost-theme")
with tempfile.TemporaryDirectory() as temp:
    config=Path(temp)/"config";shutil.copytree(ROOT/"config",config)
    def all_files():return {name:m.snapshot(config,name) for name in m.OUTPUTS}
    def cycle(name):return subprocess.run([tool,"--prepare",str(config),name],capture_output=True,text=True)
    assert cycle("luna-drift").returncode==0
    style=config/"waybar/style.css";style.write_text("/* BEGIN GHOSTTHEME */\n")
    previous=all_files()
    assert cycle("faithful-witness").returncode!=0 and all_files()==previous
    style.write_bytes((ROOT/"config/waybar/style.css").read_bytes())
    previous=all_files()
    original=m.publish
    failed=False
    def inject(path,value):
        global failed
        if path==config/"waybar/style.css" and not failed:
            failed=True
            raise OSError("fixture publication failure")
        return original(path,value)
    with patch.object(m,"publish",side_effect=inject):
        try:m.transaction(config,tool,"faithful-witness","/usr/share/backgrounds/ghostos/concepts/faithful-witness.png",True)
        except OSError:pass
        else:raise AssertionError("Injected failure not detected")
    assert failed and all_files()==previous
    assert cycle("faithful-witness").returncode==0
    assert (config/"ghostos/active-theme").read_text().strip()=="faithful-witness"
    link=config/"dunst/dunstrc";link.unlink();link.symlink_to(style)
    original_bytes=style.read_bytes()
    assert cycle("luna-drift").returncode!=0 and style.read_bytes()==original_bytes
print("Theme generation, atomic per-file publication, rollback and symlink refusal passed.")
