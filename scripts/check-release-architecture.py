#!/usr/bin/env python3
"""Regression checks for the release report and managed-overlay policy."""
import importlib.util
import json
from pathlib import Path
import tempfile

root=Path(__file__).resolve().parents[1]
def load(name):
    spec=importlib.util.spec_from_file_location(name,root/"scripts"/(name+".py"))
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
gates=load("release-evidence")
assert {"ghostpresence_and_waybar","native_utilities","vault_roundtrip",
        "focus_and_snapshot_recovery","zram_and_performance","boot_artwork_and_qt"} <= set(gates.GATES)
sync=load("sync-profile")
for script in ("sign-packages.sh","sign-update-repo.sh"):
    signing=(root/"scripts"/script).read_text()
    assert '--include-sigs ghostos.db.tar.gz' in signing
    assert 'gpg --batch --list-secret-keys "$KEY"' in signing
assert 'python "$ROOT/scripts/check-local-repo.py"' in (root/"scripts/sign-packages.sh").read_text()
signing=(root/"scripts/sign-packages.sh").read_text()
assert signing.index('python "$ROOT/scripts/check-unsigned-iso-inputs.py" "$PWD"') < signing.index('gpg --local-user "$KEY" --detach-sign')
unsigned=load("check-unsigned-iso-inputs")
with tempfile.TemporaryDirectory() as tmp:
    directory=Path(tmp)/"packages"
    directory.mkdir()
    def reject_inputs():
        try:unsigned.verify(directory)
        except ValueError:pass
        else:raise AssertionError("Invalid ISO package inventory accepted")
    reject_inputs()
    stray=directory/"unexpected.pkg.tar.zst"
    stray.write_bytes(b"fixture")
    from unittest.mock import patch
    with patch.object(unsigned,"fields",return_value={"pkgname":["unexpected"]}):
        reject_inputs()
    stray.unlink()
    stray.symlink_to(directory/"absent")
    reject_inputs()



with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)
    iso=p/"ghostos-0.5.2-alpha-x86_64.iso"
    Path(str(iso)+".sha256").write_text("a"*64+"  "+iso.name+"\n")
    Path(str(iso)+".commit").write_text("b"*40+"\n")
    report=p/"report.json"
    data=gates.template(iso)
    def save(): report.write_text(json.dumps(data))
    def reject():
        try:gates.validate(iso,report)
        except ValueError:return
        raise AssertionError("Invalid runtime report accepted")
    save();reject()
    for test in data["tests"].values():
        test.update(status="pass",evidence="synthetic regression fixture")
    save();gates.validate(iso,report)
    data["sha256"]="c"*64
    save();reject()
    data["sha256"]="a"*64
    data["tests"][gates.GATES[0]]["evidence"]=""
    save();reject()
    data["tests"].pop(gates.GATES[1])
    save();reject()

    # Check-only mode must detect drift without removing anything.
    sync.ROOT=p
    sync.TREES=(("source",p/"overlay"),)
    sync.FILES=[]
    (p/"source").mkdir()
    (p/"overlay").mkdir()
    (p/"source/current").write_text("new")
    (p/"overlay/current").write_text("old")
    (p/"overlay/stale").write_text("obsolete")
    (p/"unmanaged").write_text("preserve")
    assert len(sync.synchronize(False))==2
    assert (p/"overlay/stale").exists()
    assert (p/"overlay/current").read_text()=="old"
    sync.synchronize(True)
    assert sync.synchronize(False)==[]
    assert not (p/"overlay/stale").exists()
    assert (p/"overlay/current").read_text()=="new"
    assert (p/"unmanaged").read_text()=="preserve"
    (p/"overlay/unsafe").symlink_to(p/"unmanaged")
    try:sync.synchronize(True)
    except ValueError:pass
    else:raise AssertionError("Managed symlink accepted")
    assert (p/"unmanaged").read_text()=="preserve"
print("Release gate and profile synchronization regressions passed.")
