#!/usr/bin/env python3
"""Offline security policy and audit fixtures, no privileged changes."""
from pathlib import Path
import tempfile
import subprocess
import os

root=Path(__file__).resolve().parents[1]
body=(root/"tools/ghost-security").read_text().split("<<'PYTHON'\n",1)[1].rsplit("\nPYTHON\n",1)[0]
m={"__name__":"fixture"}
exec(compile(body,"ghost-security","exec"),m)
with tempfile.TemporaryDirectory() as temp:
    base=Path(temp)
    assert all(v["status"]=="UNKNOWN" for v in m["kernel_checks"](base).values())
    for key,allowed in m["POLICY"].items():
        path=base/key.replace(".","/")
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(str(allowed[0]))
    assert all(v["status"]=="PASS" for v in m["kernel_checks"](base).values())
    (base/"kernel/kptr_restrict").write_text("0")
    assert m["kernel_checks"](base)["kernel.kptr_restrict"]["status"]=="REVIEW"
    (base/"kernel/kptr_restrict").write_text("invalid")
    assert m["kernel_checks"](base)["kernel.kptr_restrict"]["status"]=="UNKNOWN"
    assert m["permission_check"](base/"missing",0o640)["status"]=="UNKNOWN"
    f=base/"shadow"; f.write_text("fixture"); f.chmod(0o666)
    assert m["permission_check"](f,0o640)["status"]=="REVIEW"
    link=base/"link";link.symlink_to(f)
    assert m["permission_check"](link,0o640)["status"]=="REVIEW"
    good={"exit":0,"output":"PackageRequired\nPackageTrustedOnly\nDatabaseOptional\nDatabaseTrustedOnly"}
    assert m["signature_check"](good)=="PASS"
    for policy in ("PackageNever","PackageOptional","PackageRequired PackageTrustAll"):
        assert m["signature_check"]({"exit":0,"output":policy})=="REVIEW"
    assert m["signature_check"]({"exit":0,"output":""})=="UNKNOWN"
    calls=[]
    def cmd(*args):
        calls.append(args)
        if args==("pacman-conf","--repo-list"): return {"exit":0,"output":"core\ncustom"}
        if args==("pacman-conf","SigLevel"): return good
        if args==("pacman-conf","--repo","core","SigLevel"): return {"exit":0,"output":""}
        if args==("pacman-conf","--repo","custom","SigLevel"): return {"exit":0,"output":"PackageNever"}
        return {"exit":0,"output":""}
    m["cmd"]=cmd
    report=m["collect"]()
    assert report["signatures"]["core"]["status"]=="PASS" and report["signatures"]["core"]["inherited"]
    assert report["signatures"]["custom"]["status"]=="REVIEW"
    assert all(c[0] in ("pacman-conf","systemctl","ss") for c in calls)
    assert subprocess.run(["bash",str(root/"tools/ghost-security"),"apply"],capture_output=True).returncode==2
    for line in (root/"security/60-ghostos-hardening.conf").read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            key,value=map(str.strip,line.split("=",1))
            assert int(value) in m["POLICY"][key]
print("GhostSecurity fixtures passed: kernel policy, permission checks, inherited signature policy, missing data and read-only commands.")
