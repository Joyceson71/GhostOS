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
assert {"six_theme_profiles","native_hover_sidebar","ghostcenter_controls","ghostnetwork_connectivity","ghostupdate_and_battery","themed_maintenance",
        "ghostpresence_and_waybar","native_utilities","vault_roundtrip",
        "focus_and_snapshot_recovery","zram_and_performance","boot_artwork_and_qt"} <= set(gates.GATES)
assert {"window_management","developer_workflow","luna_local_memory","luna_action_permissions",
        "luna_workspace_and_startup","optional_developer_integrations"} <= set(gates.GATES)
luna_gates={"luna_memory_upgrade_and_learning","luna_reviewed_agent_recovery",
    "luna_browser_review","luna_voice_handoff","luna_reminders_and_health","luna_dashboard_idle_backend","kernel_and_service_hardening","installed_firewall_policy"}
assert luna_gates <= set(gates.GATES)
assert len(gates.GATES)==len(set(gates.GATES))
assert {"ghostkernel_live_bios","ghostkernel_live_uefi","ghostkernel_installed_bios","ghostkernel_installed_uefi","ghostkernel_stock_recovery"} <= set(gates.GATES)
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


# Exercise the new four-package inventory and exact GhostKernel candidate pin.
# All package metadata/payloads in this fixture are synthetic, not release artifacts.
with tempfile.TemporaryDirectory() as tmp:
    fixture=Path(tmp)
    directory=fixture/"packages"
    directory.mkdir()
    versions={"calamares":"3.4.2-2","ghostctl":"0.6.0-1",
              "ghostos-memory":"0.1.0-1","linux-ghostos":"7.3.7.arch1-1.1"}
    arches={"calamares":"x86_64","ghostctl":"any","ghostos-memory":"any","linux-ghostos":"x86_64"}
    kernel_digest="86258e4680666bd06c4a5d9554f660ce16047b48e3225fb21a3e57e31047cac8"
    paths={}
    metadata={}
    for name,version in versions.items():
        file=directory/f"{name}-{version}-{arches[name]}.pkg.tar.zst"
        file.write_bytes(b"synthetic package")
        paths[name]=file
        metadata[file.name]={"pkgname":[name],"pkgver":[version],"arch":[arches[name]]}
        if name!="linux-ghostos":
            recipe=fixture/"pkgbuilds"/name/"PKGBUILD"
            recipe.parent.mkdir(parents=True)
            ver,rel=version.rsplit("-",1)
            recipe.write_text(f"pkgver={ver}\npkgrel={rel}\n")
    for name in ("ghostctl","ghost-fs","ghost-security","ghost-boot","ghost"):
        tool=fixture/"tools"/name
        tool.parent.mkdir(exist_ok=True)
        tool.write_bytes(b"fixture payload")
    memory=fixture/"pkgbuilds/ghostos-memory/50-ghostos.conf"
    memory.write_bytes(b"fixture payload")
    recipe_digest="a"*64
    def fixture_fields(file,member):
        return metadata[file.name] if member==".PKGINFO" else {"pkgbuild_sha256sum":[recipe_digest]}
    def fixture_digest(file):
        return kernel_digest if file==paths["linux-ghostos"] and file.read_bytes()==b"synthetic package" else recipe_digest
    with patch.object(unsigned,"ROOT",fixture), patch.object(unsigned,"fields",side_effect=fixture_fields), patch.object(unsigned,"extract",return_value=b"fixture payload"), patch.object(unsigned,"digest",side_effect=fixture_digest):
        assert set(unsigned.verify(directory))==set(versions)
        kernel=paths["linux-ghostos"]
        def reject_candidate(reason):
            try:unsigned.verify(directory)
            except ValueError:return
            raise AssertionError("Accepted invalid GhostKernel candidate: "+reason)
        kernel.unlink()
        reject_candidate("missing package")
        kernel.write_bytes(b"tampered package")
        reject_candidate("changed digest")
        kernel.write_bytes(b"synthetic package")
        metadata[kernel.name]["pkgver"]=["7.3.7.arch1-1.2"]
        reject_candidate("wrong version")
        metadata[kernel.name]["pkgver"]=[versions["linux-ghostos"]]
        metadata[kernel.name]["arch"]=["any"]
        reject_candidate("wrong architecture")
        metadata[kernel.name]["arch"]=["x86_64"]
        kernel.unlink()
        kernel.symlink_to(paths["calamares"])
        reject_candidate("symlink")
        kernel.unlink()
        kernel.write_bytes(b"synthetic package")
        assert set(unsigned.verify(directory))==set(versions)
print("Four-package ISO inventory and pinned GhostKernel rejection fixtures passed.")



with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)
    iso=p/"ghostos-0.5.2-alpha-x86_64.iso"
    import hashlib
    iso.write_bytes(b"release evidence fixture")
    digest=hashlib.sha256(iso.read_bytes()).hexdigest()
    Path(str(iso)+".sha256").write_text(digest+"  "+iso.name+"\n")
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
    iso.write_bytes(b"changed after test")
    reject()
    iso.write_bytes(b"release evidence fixture")
    gates.validate(iso,report)
    data["tests"]["ghostnetwork_connectivity"]["status"]="pending"
    save();reject()
    data["tests"]["ghostnetwork_connectivity"]["status"]="pass"
    save();gates.validate(iso,report)

    data["tests"]["luna_action_permissions"]={"status":"pending","evidence":""}
    save();reject()
    data["tests"]["luna_action_permissions"]=None
    save();reject()
    data["tests"]["luna_action_permissions"]={"status":"pass","evidence":"synthetic regression fixture"}
    save();gates.validate(iso,report)

    for gate in sorted(luna_gates):
        original=data["tests"].pop(gate)
        save();reject()
        data["tests"][gate]={"status":"pending","evidence":""}
        save();reject()
        data["tests"][gate]=original
    save();gates.validate(iso,report)

    data["sha256"]="c"*64
    save();reject()
    data["sha256"]=digest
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

# A release VM must use a verified candidate identity, not a previous test disk.
import hashlib
vm=load("vm-release-candidate")
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp);iso=p/"ghostos.iso";testing=p/"testing"
    testing.mkdir();iso.write_bytes(b"candidate fixture")
    digest=hashlib.sha256(iso.read_bytes()).hexdigest()
    commit="b"*40
    Path(str(iso)+".sha256").write_text(digest+"  "+iso.name+"\n")
    Path(str(iso)+".commit").write_text(commit+"\n")
    record={"schema":1,"iso":iso.name,"sha256":digest,"inputs":{"commit":commit},
        "packages":{name:"fixture" for name in ("linux","linux-ghostos","calamares","ghostctl","ghostos-memory","zram-generator","grub","hyprland")}}
    record["packages"]["linux-ghostos"]="7.3.7.arch1-1.1"
    Path(str(iso)+".build.json").write_text(json.dumps(record))
    target=vm.candidate(iso,testing)
    assert target==testing/"candidates"/(commit+"-"+digest) and not target.exists()
    iso.write_bytes(b"tampered")
    try:vm.candidate(iso,testing)
    except ValueError:pass
    else:raise AssertionError("Tampered ISO accepted")
    iso.write_bytes(b"candidate fixture")
    (testing/"candidates").symlink_to(p)
    try:vm.candidate(iso,testing)
    except ValueError:pass
    else:raise AssertionError("Symlinked VM directory accepted")
assert 'vm-release-candidate.py' in (root/"scripts/test-iso.sh").read_text()
print("Candidate-specific VM identity and tamper checks passed.")

# Short database names consumed by pacman must authenticate the same bytes.
local=load("check-local-repo")
with tempfile.TemporaryDirectory() as tmp:
    repo=Path(tmp)
    for name,content in (("ghostos.db.tar.gz",b"database"),("ghostos.db.tar.gz.sig",b"signature")):
        (repo/name).write_bytes(content)
    def reject_alias():
        try:local.verify_aliases(repo)
        except ValueError:return
        raise AssertionError("Unverified pacman alias accepted")
    reject_alias()
    (repo/"ghostos.db").symlink_to("ghostos.db.tar.gz")
    (repo/"ghostos.db.sig").symlink_to("ghostos.db.tar.gz.sig")
    local.verify_aliases(repo)
    (repo/"ghostos.db").unlink();(repo/"ghostos.db").write_bytes(b"tampered")
    reject_alias()
    (repo/"ghostos.db").write_bytes(b"database");local.verify_aliases(repo)
    (repo/"ghostos.db.sig").unlink();(repo/"ghostos.db.sig").symlink_to("missing")
    reject_alias()
assert {"animated_cursor_roles","installed_storage_maintenance"}<=set(gates.GATES)
assert 'validator["validate_report"]' in (root/"scripts/release.sh").read_text()
print("Pacman alias integrity and additional release acceptance gates passed.")

preflight=(root/"scripts/check-build-host.sh").read_text()
assert "--signer|--runtime" in preflight
assert 'verify "$repo/ghostos.db.tar.gz"' in preflight
assert 'python "$ROOT/scripts/check-local-repo.py"' in preflight
assert 'python "$ROOT/scripts/vm-release-candidate.py"' in preflight
