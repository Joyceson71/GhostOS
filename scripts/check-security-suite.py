#!/usr/bin/env python3
"""Run fixed GhostOS security regressions, with disposable user state."""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
CHECKS=(
    ("kernel_policy","check-ghost-security.py"),
    ("security_dashboard","check-ghost-shield.py"),
    ("update_trust","check-ghost-update.sh"),
    ("vault_crypto","check-ghost-vault.py"),
    ("restore_tamper_recovery","check-ghost-restore.py"),
    ("diagnostic_privacy","check-ghost-report.py"),
    ("privilege_command","check-ghost-command.py"),
    ("release_evidence","check-release-architecture.py"),
    ("dependency_metadata","check-webdev.py"),
    ("dependency_advisory_policy","check-webdev-audit.py"),
    ("luna_core","check-luna.py"),
    ("sandbox_runtime","check-security-sandbox.py"),
    ("firewall_runtime","check-security-firewall.py"),
)

def run_check(name,script,base,required=False):
    home=base/name;home.mkdir(mode=0o700)
    for directory in ("config","data","state","cache","runtime","gnupg"):
        (home/directory).mkdir(mode=0o700)
    env={"PATH":"/usr/bin:/bin","HOME":str(home),"LANG":"C.UTF-8",
         "LC_ALL":"C.UTF-8","PYTHONDONTWRITEBYTECODE":"1",
         "GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null",
         "GIT_TERMINAL_PROMPT":"0","GIT_NO_LAZY_FETCH":"1",
         "GNUPGHOME":str(home/"gnupg")}
    for key,directory in (("XDG_CONFIG_HOME","config"),("XDG_DATA_HOME","data"),
                          ("XDG_STATE_HOME","state"),("XDG_CACHE_HOME","cache"),
                          ("XDG_RUNTIME_DIR","runtime")):
        env[key]=str(home/directory)
    argv=["/bin/bash"] if script.endswith(".sh") else [sys.executable,"-B"]
    argv.append(str(ROOT/"scripts"/script))
    if name in ("sandbox_runtime","firewall_runtime") and required:argv.append("--require")
    start=time.monotonic();code=None
    # Test output contains only fixture data but is not included in reports.
    # A fixed command list avoids executing supplied project code.
    try:
        with subprocess.Popen(argv,cwd=ROOT,env=env,stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                              start_new_session=True) as proc:
            try:code=proc.wait(timeout=180)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGKILL);proc.wait()
    except OSError:pass
    status="pass" if code==0 else "skip" if code==77 and name in ("sandbox_runtime","firewall_runtime") and not required else "fail"
    return {"name":name,"script":script,"status":status,"exit_code":code,"seconds":round(time.monotonic()-start,3)}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-sandbox",action="store_true",help="Require real sandbox and isolated firewall execution")
    args=parser.parse_args()
    if os.geteuid()==0:parser.error("Run as an unprivileged user")
    start=time.monotonic()
    results=[]
    with tempfile.TemporaryDirectory(prefix="ghostos-security-") as tmp:
        for name,script in CHECKS:
            result=run_check(name,script,Path(tmp),args.require_sandbox)
            results.append(result)
            print(result["status"].upper()+": "+name,file=sys.stderr,flush=True)
    counts={status:sum(r["status"]==status for r in results) for status in ("pass","fail","skip")}
    print(json.dumps({"schema":1,"observed_utc":datetime.now(timezone.utc).isoformat(),
        "status":"failed" if counts["fail"] else "passed_with_skips" if counts["skip"] else "passed",
        "counts":counts,"seconds":round(time.monotonic()-start,3),"checks":results,
        "scope":"Source fixtures and optional real disposable sandbox and firewall; not ISO attestation or CVE scan"},indent=2))
    return 1 if counts["fail"] else 0
if __name__=="__main__":raise SystemExit(main())
