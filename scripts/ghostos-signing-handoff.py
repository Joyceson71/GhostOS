#!/usr/bin/env python3
"""Emit or verify a deterministic, unsigned signing handoff inventory."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("inputs",ROOT/"scripts/check-unsigned-iso-inputs.py")
inputs=importlib.util.module_from_spec(spec)
spec.loader.exec_module(inputs)

def inventory(directory):
    commit=subprocess.check_output(["git","-C",str(ROOT),"rev-parse","HEAD"],text=True).strip()
    if subprocess.check_output(["git","-C",str(ROOT),"status","--porcelain"],text=True).strip():
        raise ValueError("Use a clean reviewed checkout")
    packages=inputs.verify(directory)
    return {
        "schema":1,
        "source_commit":commit,
        "authorized_primary_fingerprint":"EC8BD28334A48E3115C43FF2925C7CC07B4B013E",
        "packages":[{"name":name,"filename":path.name,"bytes":path.stat().st_size,"sha256":inputs.digest(path)}
                    for name,path in sorted(packages.items())],
        "status":"unsigned_consistency_only",
    }

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory",type=Path,default=ROOT/"repo/x86_64")
    parser.add_argument("--verify",type=Path)
    args=parser.parse_args()
    try:
        current=inventory(args.directory)
        if args.verify:
            if args.verify.is_symlink() or not args.verify.is_file() or args.verify.stat().st_size>65536:
                raise ValueError("Expected regular handoff manifest of at most 64 KiB")
            if json.loads(args.verify.read_text())!=current:
                raise ValueError("Handoff does not match checkout and package inventory")
            print("Handoff matches all four package hashes and source commit. Signatures still required.")
        else:
            print(json.dumps(current,indent=2,sort_keys=True))
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as exc:
        print("BLOCKED:",exc,file=sys.stderr)
        return 1
    return 0

if __name__=="__main__":sys.exit(main())
