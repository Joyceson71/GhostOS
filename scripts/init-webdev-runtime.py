#!/usr/bin/env python3
"""Initialize only pinned pnpm/esbuild native binaries in an offline sandbox."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
def initialize(directory):
    root=Path(directory).resolve(strict=True)
    check=runpy.run_path(str(ROOT/"scripts/check-webdev.py"))
    check["inventory"]()
    for name in ("package.json","package-lock.json"):
        if (root/name).read_bytes()!=(ROOT/"dev/web"/name).read_bytes():
            raise ValueError("Staged metadata differs from reviewed source")
    lock=json.loads((root/"package-lock.json").read_text())["packages"]
    for package,scripts in (("pnpm",{"preinstall":"node install.js","postinstall":"node install.js"}),
                            ("esbuild",{"postinstall":"node install.js"})):
        location=root/"node_modules"/package
        if location.resolve()!=location or not (location/"install.js").is_file() or (location/"install.js").is_symlink():
            raise ValueError("Unexpected native setup path")
        meta=json.loads((location/"package.json").read_text())
        if meta["version"]!=lock["node_modules/"+package]["version"] or meta["name"]!=package:
            raise ValueError("Installed package does not match lock")
        actual={k:v for k,v in meta.get("scripts",{}).items() if k in ("preinstall","install","postinstall")}
        if actual!=scripts:raise ValueError("Unexpected native setup scripts")
    if not Path("/usr/bin/bwrap").is_file():raise ValueError("Bubblewrap required; no unsandboxed fallback")
    argv=["/usr/bin/bwrap","--unshare-all","--die-with-parent","--cap-drop","ALL",
        "--ro-bind","/usr","/usr","--symlink","usr/bin","/bin","--symlink","usr/lib","/lib",
        "--symlink","usr/lib","/lib64","--proc","/proc","--dev","/dev","--tmpfs","/tmp",
        "--clearenv","--setenv","PATH","/usr/bin","--setenv","HOME","/tmp","--setenv","LANG","C.UTF-8",
        "--bind",str(root),"/workspace","--chdir","/workspace","/usr/bin/node"]
    for package in ("pnpm","esbuild"):
        subprocess.run([*argv,"/workspace/node_modules/"+package+"/install.js"],check=True,timeout=30,
            env={"PATH":"/usr/bin","LANG":"C.UTF-8"},stdin=subprocess.DEVNULL)
    for name in ("package.json","package-lock.json"):
        if (root/name).read_bytes()!=(ROOT/"dev/web"/name).read_bytes():
            raise ValueError("Native setup changed reviewed metadata")
if __name__=="__main__":
    if len(sys.argv)!=2 or os.geteuid()==0:raise SystemExit("Usage: init-webdev-runtime.py STAGED_TOOLKIT (normal user)")
    try:initialize(sys.argv[1])
    except (ValueError,OSError,KeyError,TypeError,subprocess.SubprocessError) as exc:
        raise SystemExit("Native setup failed: "+str(exc))
