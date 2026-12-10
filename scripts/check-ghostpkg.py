#!/usr/bin/env python3
import importlib.machinery
import importlib.util
from pathlib import Path
loader=importlib.machinery.SourceFileLoader("ghostpkg",str(Path(__file__).resolve().parents[1]/"tools/ghostpkg"))
spec=importlib.util.spec_from_loader(loader.name,loader);m=importlib.util.module_from_spec(spec);loader.exec_module(m)
calls=[]
def fake(*args):
    calls.append(args)
    if args==(m.CONF,"--repo-list"):return "core\nextra\n"
    if args[0]==m.CONF:return "PackageRequired\nPackageTrustedOnly\nDatabaseOptional\nDatabaseTrustedOnly\n"
    if args[:2]==(m.PACMAN,"-Sp"):return "extra demo 1.0-1\n"
    if args[:2]==(m.PACMAN,"-Rp"):return "demo 1.0-1\n"
    raise AssertionError(args)
m.run=fake
assert m.preview("plan-install",["demo"])["packages"]==[{"repository":"extra","name":"demo","version":"1.0-1"}]
assert m.preview("plan-remove",["demo"])["executed"] is False
for values in (["--nodeps"],["a/b"],["a","a"],["a\nb"],["bash"],["linux-ghostos"]):
    count=len(calls)
    try:m.preview("plan-remove",values)
    except ValueError:pass
    else:raise AssertionError("Unsafe removal accepted")
    assert len(calls)==count
assert all("-y" not in x and "-U" not in x and "sudo" not in x for x in calls)
m.run=lambda *a: "ghostos\n" if a[1]=="--repo-list" else "PackageRequired\nPackageTrustedOnly\nDatabaseOptional\nDatabaseTrustedOnly\n"
try:m.preview("plan-install",["demo"])
except ValueError:pass
else:raise AssertionError("Weak GhostOS database policy accepted")
print("GhostPkg fixtures passed: dependency preview, protected names, argument rejection and trust policy.")

# Upgrade previews use cached metadata only and accept an empty plan.
def upgrade_fixture(rows="", after="demo 1.0-1\n"):
    calls=[]
    def fake_upgrade(*args):
        calls.append(args)
        if args==(m.CONF,"--repo-list"):return "core\nextra\n"
        if args[0]==m.CONF:return "PackageRequired\nPackageTrustedOnly\nDatabaseOptional\nDatabaseTrustedOnly\n"
        if args==(m.PACMAN,"-Q"):
            return "demo 1.0-1\n" if calls.count(args)==1 else after
        if args==(m.PACMAN,"-Sup","--noconfirm","--print-format","%r %n %v"):return rows
        raise AssertionError(args)
    m.run=fake_upgrade
    return calls
calls=upgrade_fixture()
assert m.plan_upgrade()["planned_count"]==0
assert all("-y" not in x and "-U" not in x and "sudo" not in x for x in calls)
upgrade_fixture("extra demo 2.0-1\ncore dep 1.0-1\n")
plan=m.plan_upgrade()
assert plan["planned_count"]==2 and plan["executed"] is False
assert plan["packages"][0]["installed_version"]=="1.0-1"
assert plan["packages"][1]["installed_version"] is None
for rows,after in (("other demo 2.0-1\n","demo 1.0-1\n"),
                   ("extra demo 2.0-1\ncore demo 2.0-1\n","demo 1.0-1\n"),
                   ("extra demo 2.0-1\n","demo 2.0-1\n")):
    upgrade_fixture(rows,after)
    try:m.plan_upgrade()
    except ValueError:pass
    else:raise AssertionError("Unreliable upgrade plan accepted")
print("GhostPkg full-system preview fixtures passed: empty, upgrade, new dependency, unknown repository, duplicate and changed inventory.")

# Review confirmation is a receipt, never a package transaction.
import tempfile
import json
import copy
def review_fixture(version="1.0-1"):
    def query(*args):
        if args==(m.CONF,"--repo-list"):return "core\nextra\n"
        if args[0]==m.CONF:return "PackageRequired\nPackageTrustedOnly\nDatabaseOptional\nDatabaseTrustedOnly\n"
        if args==(m.PACMAN,"-Q"):return "demo "+version+"\n"
        if args[:2]==(m.PACMAN,"-Sup"):return "extra demo 2.0-1\n"
        raise AssertionError(args)
    m.run=query
review_fixture()
envelope=m.review_plan("install",["demo"])
receipt=m.confirm_review(envelope,envelope["sha256"])
assert receipt["executed"] is False and receipt["status"]=="review-confirmed-only"
def reject(fn):
    try:fn()
    except (ValueError,OSError):pass
    else:raise AssertionError("Invalid review accepted")
bad=copy.deepcopy(envelope);bad["review"]["targets"]=["other"]
reject(lambda:m.confirm_review(bad,envelope["sha256"]))
reject(lambda:m.confirm_review(envelope,"0"*64))
review_fixture("1.1-1")
reject(lambda:m.confirm_review(envelope,envelope["sha256"]))
review_fixture()
with tempfile.TemporaryDirectory() as temp:
    d=Path(temp)
    path=d/"plan.json";path.write_text(json.dumps(envelope))
    assert m.read_review(path)==envelope
    link=d/"link";link.symlink_to(path)
    reject(lambda:m.read_review(link))
    file=Path(m.record_receipt(d,receipt))
    assert file.stat().st_mode & 0o777==0o600
    assert json.loads(file.read_text())==receipt
    d.chmod(0o755)
    reject(lambda:m.record_receipt(d,receipt))
    d.chmod(0o700)
print("GhostPkg review fixtures passed: exact digest, stale inventory, tampered review, private receipts and symlink rejection.")
