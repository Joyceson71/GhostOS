#!/usr/bin/env python3
"""Exercise core diagnostics without modifying services, swap, or packages."""
import os
from pathlib import Path
import subprocess
import tempfile

root=Path(__file__).resolve().parents[1]
tool=root/"tools/ghostctl"
with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp)
    bindir=base/"bin"
    bindir.mkdir()
    log=base/"commands"
    for name in ("systemd-analyze","systemctl","systemd-detect-virt","free","zramctl","swapon","findmnt","df","lsblk","pacman","pacman-conf","sudo"):
        p=bindir/name
        p.write_text("""#!/bin/bash
echo "${0##*/} $*" >> "$GHOST_TEST_LOG"
case "${0##*/}" in
    systemd-analyze)
        if [[ "$1" == blame ]]; then for i in {1..20}; do echo "unit-$i"; done; else echo "boot fixture"; fi ;;
    systemctl) if [[ "$1" == is-active || "$1" == is-enabled ]]; then exit 1; fi ;;
    systemd-detect-virt) echo none; exit 1 ;;
    pacman) [[ "$1" == -Q ]] || exit 99; echo "$2 fixture";;
    sudo) exit 99 ;;
    *) echo fixture ;;
esac
""")
        p.chmod(0o755)
    env=dict(os.environ, PATH=str(bindir)+":"+os.environ["PATH"],GHOST_TEST_LOG=str(log))
    def run(*args):
        return subprocess.check_output(["bash",str(tool),*args],env=env,text=True)
    assert "Ghostctl v0.5.0" in run("version")
    assert "Core Management" in run("help")
    report=run("boot")
    assert "unit-15" in report and "unit-16" not in report
    assert "Failed units" in report and "Guest services" in report
    assert "Compressed swap" in run("memory")
    assert "No trim executed" in run("storage")
    assert "Configured package repositories" in run("packages")
    assert "Running kernel modules" in run("doctor")
    assert subprocess.run(["bash",str(tool),"invalid"],env=env,capture_output=True).returncode==2
    calls=log.read_text().splitlines()
    for call in calls:
        if call.startswith("systemctl "):
            assert call.split()[1] in ("--failed","show","is-active","is-enabled"),call
        if call.startswith("pacman "):
            assert call.split()[1]=="-Q",call
        assert not call.startswith("sudo "),call
        if call.startswith("swapon "):
            assert call=="swapon --show",call
print("Ghostctl core diagnostics fixtures passed; no privileged changes.")
