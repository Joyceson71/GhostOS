#!/usr/bin/env python3
"""Explicit online advisory review of the public pinned GhostOS toolkit."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
LEVELS=("info","low","moderate","high","critical")
MAX_REPORT=8*1024*1024

def assess(raw,code):
    if len(raw)>MAX_REPORT:raise ValueError("Advisory response too large")
    data=json.loads(raw)
    if not isinstance(data,dict) or data.get("error") or not isinstance(data.get("vulnerabilities"),dict):
        raise ValueError("No usable advisory response")
    counts=data["metadata"]["vulnerabilities"]
    if not isinstance(counts,dict) or any(type(counts.get(k)) is not int or counts[k]<0 for k in (*LEVELS,"total")):
        raise ValueError("Invalid advisory counts")
    if sum(counts[k] for k in LEVELS)!=counts["total"]:
        raise ValueError("Inconsistent advisory counts")
    actual={k:0 for k in LEVELS}
    for row in data["vulnerabilities"].values():
        if not isinstance(row,dict) or row.get("severity") not in LEVELS:raise ValueError("Invalid advisory entry")
        actual[row["severity"]]+=1
    if any(actual[k]!=counts[k] for k in LEVELS):raise ValueError("Advisory inventory mismatch")
    blocked=bool(counts["high"] or counts["critical"])
    if code!=(1 if blocked else 0):raise ValueError("Unexpected audit exit status")
    return {"status":"blocked" if blocked else "pass","counts":{k:counts[k] for k in (*LEVELS,"total")}}

def audit():
    # The source metadata is fixed; do not accept arbitrary project directories.
    runpy.run_path(str(ROOT/"scripts/check-webdev.py"))["inventory"]()
    manifest=(ROOT/"dev/web/package.json").read_bytes()
    lock=(ROOT/"dev/web/package-lock.json").read_bytes()
    with tempfile.TemporaryDirectory(prefix="ghostos-npm-audit-") as tmp:
        base=Path(tmp)
        (base/"package.json").write_bytes(manifest)
        (base/"package-lock.json").write_bytes(lock)
        for name in ("home","cache"):(base/name).mkdir(mode=0o700)
        for name in ("user.npmrc","global.npmrc"):(base/name).touch(mode=0o600)
        env={"PATH":"/usr/bin:/bin","HOME":str(base/"home"),"LANG":"C.UTF-8",
             "NPM_CONFIG_USERCONFIG":str(base/"user.npmrc"),"NPM_CONFIG_GLOBALCONFIG":str(base/"global.npmrc"),
             "NPM_CONFIG_CACHE":str(base/"cache"),"NPM_CONFIG_REGISTRY":"https://registry.npmjs.org/",
             "NPM_CONFIG_IGNORE_SCRIPTS":"true","NPM_CONFIG_FETCH_RETRIES":"0","NPM_CONFIG_FETCH_TIMEOUT":"30000"}
        with tempfile.TemporaryFile() as output:
            proc=subprocess.run(["/usr/bin/npm","audit","--package-lock-only","--ignore-scripts","--audit-level=high","--json"],
                cwd=base,env=env,stdin=subprocess.DEVNULL,stdout=output,stderr=subprocess.DEVNULL,timeout=75)
            output.seek(0)
            result=assess(output.read(MAX_REPORT+1),proc.returncode)
        if (base/"package.json").read_bytes()!=manifest or (base/"package-lock.json").read_bytes()!=lock:
            raise ValueError("Audit changed staged input")
    if (ROOT/"dev/web/package.json").read_bytes()!=manifest or (ROOT/"dev/web/package-lock.json").read_bytes()!=lock:
        raise ValueError("Source changed during audit")
    return {**result,"observed_utc":datetime.now(timezone.utc).isoformat(),
            "manifest_sha256":hashlib.sha256(manifest).hexdigest(),"lock_sha256":hashlib.sha256(lock).hexdigest(),
            "registry":"https://registry.npmjs.org/","scope":"Public pinned npm toolkit only",
            "note":"Known advisory findings, including transitive effects; not an OS-wide vulnerability scan or exploitability assessment."}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--online",action="store_true",help="Send public toolkit dependency metadata to the npm registry")
    args=parser.parse_args()
    if not args.online:parser.error("Explicit --online required")
    if os.geteuid()==0:parser.error("Run as a normal user")
    try:result=audit()
    except (ValueError,OSError,KeyError,TypeError,RecursionError,subprocess.SubprocessError):
        print(json.dumps({"status":"unavailable","note":"Advisory audit failed; do not treat as a clean result."}))
        return 1
    print(json.dumps(result,indent=2))
    return 2 if result["status"]=="blocked" else 0
if __name__=="__main__":raise SystemExit(main())
