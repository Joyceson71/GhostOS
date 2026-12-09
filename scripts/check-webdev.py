#!/usr/bin/env python3
"""Inspect pinned toolkit metadata and installed commands without executing them."""
import argparse
import base64
import binascii
import json
import os
from pathlib import Path
import re
from urllib.parse import urlparse

ROOT=Path(__file__).resolve().parents[1]
# Only the known native binary initialization steps are permitted. No
# generic dependency lifecycle execution.
INSTALL_SCRIPTS={"node_modules/pnpm","node_modules/esbuild","node_modules/fsevents"}
def valid_integrity(value):
    if not isinstance(value,str) or not value.startswith("sha512-"):return False
    try:return len(base64.b64decode(value[7:],validate=True))==64
    except (ValueError,binascii.Error):return False

def inventory():
    tools=json.loads((ROOT/"dev/web/tools.json").read_text())
    manifest=json.loads((ROOT/"dev/web/package.json").read_text())
    lock=json.loads((ROOT/"dev/web/package-lock.json").read_text())
    deps=manifest["dependencies"]
    if not manifest.get("private") or set(deps)!=set(tools["packages"]):
        raise ValueError("Toolkit inventory mismatch")
    if lock["lockfileVersion"]!=3 or lock["packages"][""]["dependencies"]!=deps:
        raise ValueError("Lockfile does not match toolkit")
    for key,version in deps.items():
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+",version) or lock["packages"]["node_modules/"+key]["version"]!=version:
            raise ValueError("Unpinned or mismatched dependency: "+key)
    for name,entry in lock["packages"].items():
        if not name:continue
        url=urlparse(entry["resolved"])
        if url.scheme!="https" or url.netloc!="registry.npmjs.org" or url.query or url.fragment or not valid_integrity(entry.get("integrity")):
            raise ValueError("Unexpected package source or integrity: "+name)
    if {name for name,entry in lock["packages"].items() if entry.get("hasInstallScript")}!=INSTALL_SCRIPTS:
        raise ValueError("Unexpected dependency install-script inventory")
    fsevents=lock["packages"]["node_modules/fsevents"]
    if fsevents.get("os")!=["darwin"] or fsevents.get("optional") is not True:
        raise ValueError("Unexpected fsevents platform policy")
    return tools,deps

def installed(kit,binpath):
    tools,deps=inventory()
    errors=[]
    for package,expected in deps.items():
        try:actual=json.loads((kit/"node_modules"/package/"package.json").read_text())["version"]
        except (OSError,ValueError,KeyError):actual="missing"
        print(package+": "+actual)
        if actual!=expected:errors.append(package)
    for command in tools["commands"]:
        target=kit/"node_modules/.bin"/command
        link=binpath/command
        if not target.is_file() or not os.access(target,os.X_OK) or not link.is_file() or link.resolve()!=target.resolve():
            errors.append(command+" command")
    if errors:raise ValueError("Missing or mismatched toolkit entries: "+", ".join(errors))

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed",action="store_true")
    args=parser.parse_args()
    try:
        tools,deps=inventory()
        if args.installed:
            installed(Path(os.environ.get("XDG_DATA_HOME",str(Path.home()/".local/share")))/"ghostos/webdev",Path.home()/".local/bin")
        print("Toolkit metadata verified; "+str(len(deps))+" pinned direct dependencies.")
    except (OSError,ValueError,KeyError,TypeError) as exc:parser.exit(1,str(exc)+"\n")
