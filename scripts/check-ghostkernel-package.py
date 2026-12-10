#!/usr/bin/env python3
"""Reject malformed kernel packages before invoking QEMU."""
import importlib.util
import io
from pathlib import Path
import tarfile
import tempfile

spec=importlib.util.spec_from_file_location("verifier",Path(__file__).with_name("ghostkernel-verify-boot.py"))
mod=importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
release="7.3.7-arch1-1.1-ghostos"
prefix="usr/lib/modules/"+release+"/"
def reject(path,entries):
    with tarfile.open(path,"w:zst") as archive:
        for name,kind,data in entries:
            member=tarfile.TarInfo(name)
            member.type=kind
            member.size=len(data)
            archive.addfile(member,io.BytesIO(data))
    try:mod.verify(path,"linux-ghostos","7.3.7.arch1-1.1",release)
    except ValueError:return
    raise AssertionError("Malformed candidate accepted")
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/"fixture.pkg.tar.zst"
    for entries in (
        [("../escape",tarfile.REGTYPE,b"x")],
        [("/absolute",tarfile.REGTYPE,b"x")],
        [("usr/lib/modules/stock/vmlinuz",tarfile.REGTYPE,b"x")],
        [(prefix+"vmlinuz",tarfile.SYMTYPE,b"")],
        [(prefix+"unexpected",tarfile.REGTYPE,b"x")],
        [(".PKGINFO",tarfile.REGTYPE,b"x"),(".PKGINFO",tarfile.REGTYPE,b"x")],
        [(".PKGINFO",tarfile.REGTYPE,b"x")],
    ):
        reject(path,entries)
print("Seven malformed package cases rejected before boot.")

mod.verify_inventory(b"kernel/a.ko\nkernel/b.ko\n",{"kernel/a.ko","kernel/b.ko"})
for order,packed in (
    (b"kernel/a.ko\n",{"kernel/a.ko","kernel/b.ko"}),
    (b"kernel/a.ko\nkernel/b.ko\n",{"kernel/a.ko"}),
    (b"kernel/a.ko\nkernel/a.ko\n",{"kernel/a.ko"}),
    (b"kernel/../a.ko\n",{"kernel/../a.ko"}),
    (b"",set()),
):
    try:mod.verify_inventory(order,packed)
    except ValueError:pass
    else:raise AssertionError("Invalid module inventory accepted")
print("Module inventory fixtures passed: complete inventory and five rejection cases.")

# Test the exact kernel signature trailer parser without any private keys.
elf=b"\x7fELF"+b"fixture-module"
signature=b"fixture-pkcs7"
header=bytes((0,0,2,0,0,0,0,0))+len(signature).to_bytes(4,"big")
assert mod.unsigned_fixture(elf+signature+header+mod.SIGNATURE_MARKER)==elf
for invalid in (elf,mod.SIGNATURE_MARKER,elf+signature+bytes(12)+mod.SIGNATURE_MARKER,
                elf+signature+header[:-4]+(99999).to_bytes(4,"big")+mod.SIGNATURE_MARKER):
    try:mod.unsigned_fixture(invalid)
    except ValueError:pass
    else:raise AssertionError("Invalid signature trailer accepted")
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/"candidate.pkg.tar.zst";path.write_bytes(b"fixture")
    try:mod.verify_project_signature(path)
    except ValueError:pass
    else:raise AssertionError("Missing signature accepted")
    Path(str(path)+".sig").write_bytes(b"not a signature")
    try:mod.verify_project_signature(path)
    except ValueError:pass
    else:raise AssertionError("Invalid signature accepted")
print("Signature trailer and project signature rejection fixtures passed.")

# Pin the version/release and recipe digest together; never cross-accept
# an earlier package as the new source-patched candidate.
v1="7.3.7.arch1-1.1";v2="7.3.7.arch1-1.2"
r1,h1=mod.CANDIDATES[v1];r2,h2=mod.CANDIDATES[v2]
assert h1!=h2 and len(h1)==len(h2)==64
assert mod.candidate_recipe(v1,r1)==h1
assert mod.candidate_recipe(v2,r2)==h2
for version,release,hashes in (
    (v1,r2,[h1]),(v2,r1,[h2]),("unknown",r2,[h2]),
    (v1,r1,[h2]),(v2,r2,[h1]),(v2,r2,[h2,h2]),
    (v2,r2,[]),
):
    try:mod.verify_candidate_recipe({"pkgbuild_sha256sum":hashes},version,release)
    except ValueError:pass
    else:raise AssertionError("Mismatched build identity accepted")
mod.verify_candidate_recipe({"pkgbuild_sha256sum":[h1]},v1,r1)
mod.verify_candidate_recipe({"pkgbuild_sha256sum":[h2]},v2,r2)
print("Version-bound recipe fixtures passed: two valid identities, seven invalid combinations.")

# The paired 1.3 experiment must never cross-accept a 1.1 or 1.2 recipe.
v3="7.3.7.arch1-1.3"
r3,h3=mod.CANDIDATES[v3]
assert h3 not in {h1,h2}
mod.verify_candidate_recipe({"pkgbuild_sha256sum":[h3]},v3,r3)
for version,release,hashes in (
    (v3,r1,[h3]),(v3,r2,[h3]),(v1,r3,[h1]),(v2,r3,[h2]),
    (v3,r3,[h1]),(v3,r3,[h2]),(v1,r1,[h3]),(v2,r2,[h3]),
):
    try:mod.verify_candidate_recipe({"pkgbuild_sha256sum":hashes},version,release)
    except ValueError:pass
    else:raise AssertionError("Cross-version paired recipe accepted")
print("Paired kernel recipe identity: valid 1.3 and eight cross-version rejections.")

# Check that the two independent inspectors agree on the paired identity.
import runpy
headers=runpy.run_path(str(Path(__file__).with_name("ghostkernel-headers-audit.py")))
assert (headers["VERSION"],headers["RELEASE"],headers["RECIPE"])==(v3,r3,h3)
print("Kernel and headers inspectors agree on the 1.3 identity.")

# Split-package build metadata: compare shared fields, not package names/options.
context={"format":["2"],"builddate":["1796883288"],"builddir":["/build"],
         "startdir":["/source"],"buildtool":["makepkg"],"buildtoolver":["7.1.0"],
         "packager":["Fixture"],"buildenv":["check","!sign"],"installed":["a-1-1-any","b-2-1-x86_64"]}
expected=mod.paired_build_context(context)
assert mod.paired_build_context(dict(context,pkgname=["linux-ghostos-headers"],options=["strip"],installed=list(reversed(context["installed"]))))==expected
for key,value in (("builddate",["1796883289"]),("builddir",["/other"]),
                  ("startdir",["/other"]),("buildtool",["other"]),
                  ("buildtoolver",["7.2.0"]),("packager",["Other"]),
                  ("buildenv",["!check","!sign"]),("installed",["a-1-1-any"])):
    assert mod.paired_build_context(dict(context,**{key:value}))!=expected
for invalid in (dict(context,format=["1"]),dict(context,builddate=["unknown"]),
                dict(context,builddate=["1","2"]),dict(context,installed=[]),
                dict(context,installed=["a","a"]),dict(context,buildenv=[""]),
                {k:v for k,v in context.items() if k!="startdir"}):
    try:mod.paired_build_context(invalid)
    except ValueError:pass
    else:raise AssertionError("Invalid split build context accepted")
print("Split build context fixtures passed: matching pair, eight mismatches and seven invalid contexts.")

# Distribution signatures alone cannot promote an unverified rebuild.
for version,digest in mod.SIGNED_CANDIDATE_PINS.items():
    p=Path("linux-ghostos-"+version+"-x86_64.pkg.tar.zst")
    mod.check_signed_candidate_identity(p,version,digest)
    for wrong,wrong_digest in ((p,"0"*64),(Path("renamed.pkg.tar.zst"),digest)):
        try:mod.check_signed_candidate_identity(wrong,version,wrong_digest)
        except ValueError:pass
        else:raise AssertionError("Unpinned signed package accepted")
try:mod.check_signed_candidate_identity(Path("linux-ghostos-7.3.7.arch1-1.3-x86_64.pkg.tar.zst"),"7.3.7.arch1-1.3","0"*64)
except ValueError:pass
else:raise AssertionError("Unqualified signed 1.3 accepted")
print("Signed candidate identity fixtures passed: two accepted, five rejected.")

# Reject false success evidence before normalizing the boot transcript.
markers=[b"GHOSTKERNEL_UNSIGNED_MODULE_REJECTED name=loop",
         b"GHOSTKERNEL_SIGNED_MODULE_OK name=loop",
         ("GHOSTKERNEL_BOOT_OK release="+release).encode()]
good=b"\r\n".join(markers)+b"\r\n"
assert mod.validate_boot_result(0,good,release)==markers
bad=[(1,good),(0,b""),(0,good+good),(0,b"\n".join(reversed(markers))),
     (0,good+b"GHOSTKERNEL_BOOT_OK release=wrong\n"),(0,good+b"Kernel panic - not syncing\n"),
     (0,good+b"x"*1048576)]
bad.extend((0,good.replace(marker,b"")) for marker in markers)
for code,output in bad:
    try:mod.validate_boot_result(code,output,release)
    except ValueError:pass
    else:raise AssertionError("False boot success accepted")
print("Guest boot transcript fixtures passed: one valid and ten rejected.")
