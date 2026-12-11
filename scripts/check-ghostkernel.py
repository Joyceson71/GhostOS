#!/usr/bin/env python3
"""Offline regression tests for the experimental kernel profile."""
import importlib.util
from pathlib import Path
import tempfile

root=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("ghostkernel",root/"scripts/ghostkernel-profile.py")
mod=importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

def reject(function,*args):
    try:
        function(*args)
    except ValueError:
        return
    raise AssertionError("Expected fail-closed behavior")

with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp)
    stock=base/"stock"
    result=base/"result"
    baseline="CONFIG_HZ=1000\nCONFIG_HZ_1000=y\n# CONFIG_HZ_250 is not set\nCONFIG_EXAMPLE_OTHER=m\n# CONFIG_EXAMPLE_DISABLED is not set\n"
    baseline+="".join(f"CONFIG_{symbol}=y\n" for symbol in sorted(mod.PROTECTED))
    stock.write_text(baseline)
    good=baseline.replace("CONFIG_HZ=1000","CONFIG_HZ=250").replace("CONFIG_HZ_1000=y","# CONFIG_HZ_1000 is not set").replace("# CONFIG_HZ_250 is not set","CONFIG_HZ_250=y")
    result.write_text(good)
    mod.verify_config(stock,result)
    for symbol in mod.PROTECTED:
        result.write_text(good.replace(f"CONFIG_{symbol}=y\n",f"# CONFIG_{symbol} is not set\n"))
        reject(mod.verify_config,stock,result)
    result.write_text(baseline)
    reject(mod.verify_config,stock,result)
    result.write_text(good+"CONFIG_HZ_1000=y\n")
    reject(mod.verify_config,stock,result)
    for changed in (
        good.replace("CONFIG_EXAMPLE_OTHER=m","CONFIG_EXAMPLE_OTHER=y"),
        good.replace("CONFIG_EXAMPLE_OTHER=m\n",""),
        good.replace("# CONFIG_EXAMPLE_DISABLED is not set","CONFIG_EXAMPLE_DISABLED=y"),
        good+"# CONFIG_NEW_SYMBOL is not set\n",
        good+"CONFIG_EXAMPLE_OTHER=m\n",
        good+"CONFIG_EXAMPLE_OTHER=\n",
        good+"# CONFIG_EXAMPLE_DISABLED is not set\n",
        good.replace("# CONFIG_HZ_1000 is not set\n",""),
    ):
        result.write_text(changed)
        reject(mod.verify_config,stock,result)
    reject(mod.transform,"pkgbase=linux\n")
    (base/"PKGBUILD").write_text("unreviewed")
    reject(mod.verify_inputs,base)
    assert len(mod.UPSTREAM_COMMIT)==40 and len(mod.UPSTREAM_TAG_OBJECT)==40 and len(mod.UPSTREAM_SIGNER)==40 and all(len(v)==64 for v in mod.INPUTS.values())
    shell=(root/"scripts/ghostkernel.sh").read_text()
    assert "tag="+mod.UPSTREAM_TAG in shell and "commit="+mod.UPSTREAM_COMMIT in shell
    # Check each source-authentication path, rather than assuming a
    # fixed number of calls across an evolving shell script.
    for start,end in (
        ("check_stage() {","with_source_keys() ("),
        ("    prepare)","    prepare-patched|prepare-headers)"),
        ("    prepare-patched|prepare-headers)","    verify-source)"),
        ("    resume-headers)","    *)"),
    ):
        branch=shell.split(start,1)[1].split(end,1)[0]
        assert 'verify-tag "$stage/fetch"' in branch, start
    resume=shell.split("    resume-headers)",1)[1].split("    *)",1)[0]
    for required in ('git merge-base --is-ancestor', 'git diff --quiet',
                     'sha256sum -c -', 'patch --dry-run --batch --reverse --fuzz=0',
                     'with_source_keys makepkg --verifysource --noconfirm',
                     'with_source_keys nice -n 10 makepkg --noextract --nosign --clean --noconfirm'):
        assert required in resume, required
    assert resume.index("makepkg --verifysource") < resume.index("makepkg --noextract")
    for forbidden in ("--skipinteg","--skippgpcheck","--skipchecksums"):
        assert forbidden not in resume
print("GhostKernel profile fixtures passed; exact configuration delta, protected features, duplicate/missing settings and modified inputs rejected.")

assert "verify-source)" in shell
assert "with_source_keys makepkg --verifysource --noconfirm" in shell
assert "GNUPGHOME=$(mktemp -d)" in shell
assert 'cmp "$f" "$GNUPGHOME/pinned.asc"' in shell
