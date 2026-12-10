#!/usr/bin/env python3
"""Pinned Arch kernel profile transformation; never installs a kernel."""
import argparse
import hashlib
import re
import subprocess
import tempfile
from pathlib import Path

UPSTREAM_URL = "https://gitlab.archlinux.org/archlinux/packaging/packages/linux.git"
UPSTREAM_TAG = "7.3.7.arch1-1"
UPSTREAM_COMMIT = "6e2a8d17ec6ea57eee1e0e8b239b9a49d5d0da38"
UPSTREAM_TAG_OBJECT = "3a71cfc86ecfecfeed1a13ab50dea0d1380412b6"
UPSTREAM_SIGNER = "83BC8889351B5DEBBB68416EB8AC08600F108CDF"
INPUTS = {
    "PKGBUILD": "1ffb3038580fa123adb3a31a866051da3b2ec528fe045880dccca6100fd10f3c",
    "config.x86_64": "53425f7810565a8795f8d0e8b2f37eb8ea0a2c4c63fa25b36c198a365f681a4f",
}
# These values are unchanged from the pinned Arch configuration.
PROTECTED = {
    "PREEMPT_DYNAMIC", "NO_HZ", "HIGH_RES_TIMERS", "X86_64", "SMP",
    "EFI_STUB", "BLK_DEV_INITRD", "DEVTMPFS", "DEVTMPFS_MOUNT",
    "BLK_DEV_NVME", "VIRTIO_BLK", "VIRTIO_PCI", "EXT4_FS", "ZRAM",
    "ZRAM_BACKEND_LZ4", "ZSMALLOC", "DRM_AMDGPU", "DRM_I915", "DRM_XE",
    "DRM_NOUVEAU", "USB", "WLAN", "SND", "X86_AMD_PSTATE",
    "SECURITY", "CPU_MITIGATIONS", "RANDOMIZE_BASE", "STACKPROTECTOR",
    "STACKPROTECTOR_STRONG", "SLAB_FREELIST_RANDOM", "SLAB_FREELIST_HARDENED",
    "HARDENED_USERCOPY", "FORTIFY_SOURCE", "STRICT_KERNEL_RWX",
    "STRICT_MODULE_RWX", "MODULES", "MODULE_SIG", "MODULE_SIG_ALL",
    "DEBUG_INFO_BTF", "DEBUG_INFO_BTF_MODULES", "RUST",
    "SECURITY_LOCKDOWN_LSM", "SECURITY_LANDLOCK", "INIT_ON_ALLOC_DEFAULT_ON",
    "HARDENED_USERCOPY_DEFAULT_ON", "RUST_OVERFLOW_CHECKS", "KFENCE",
    "VMAP_STACK", "RANDOMIZE_KSTACK_OFFSET_DEFAULT", "BPF_UNPRIV_DEFAULT_OFF",
    "X86_KERNEL_IBT",
}

def require(ok, message):
    if not ok:
        raise ValueError(message)

def replace_once(text, before, after):
    require(text.count(before) == 1, "Pinned recipe marker changed: " + before[:80])
    return text.replace(before, after, 1)

def transform(recipe):
    recipe=replace_once(recipe,"pkgbase=linux\n","pkgbase=linux-ghostos\n")
    recipe=replace_once(recipe,"pkgrel=1\n","pkgrel=1.1\n")
    recipe=replace_once(recipe,"pkgdesc='Linux'","pkgdesc='GhostOS experimental Linux (250 Hz)'")
    recipe=replace_once(recipe,"export KBUILD_BUILD_HOST=archlinux","export KBUILD_BUILD_HOST=ghostos")
    recipe=replace_once(recipe,"\n  # htmldocs\n  graphviz\n  imagemagick\n  python-sphinx\n  python-yaml\n  texlive-latexextra\n","\n")
    recipe=replace_once(recipe,"  cp ../config.$CARCH .config\n  make olddefconfig","""  cp ../config.$CARCH .config
  scripts/config --disable HZ_1000 --enable HZ_250 --set-val HZ 250
  make olddefconfig
  python "$startdir/ghostkernel-profile.py" verify-config "../config.$CARCH" .config""")
    recipe=replace_once(recipe,'  make -s kernelrelease > version','''  make -s kernelrelease > version
  [[ $(<version) == *-ghostos ]] || { echo "Unexpected kernel release"; return 1; }''')
    recipe=replace_once(recipe,"  make htmldocs SPHINXOPTS=-QT &\n  local pid_docs=$!\n\n  make all\n  make -C tools/bpf/bpftool vmlinux.h feature-clang-bpf-co-re=1\n  wait $pid_docs","  make -j2 all")
    recipe=replace_once(recipe,"  replaces=(\n    virtualbox-guest-modules-arch\n    wireguard-arch\n  )\n","")
    recipe=replace_once(recipe,'    "$pkgbase-headers: headers and scripts for building modules"\n', "")
    recipe=replace_once(recipe,'pkgname=(\n  "$pkgbase"\n  "$pkgbase-headers"\n  "$pkgbase-docs"\n)','pkgname=("$pkgbase")')
    return recipe

def config_values(path):
    return dict(re.findall(r"^CONFIG_(\w+)=(.*)$",path.read_text(),re.M))

def verify_config(base, effective):
    original=config_values(base)
    final=config_values(effective)
    require(original.get("HZ")=="1000" and original.get("HZ_1000")=="y","Unexpected baseline tick")
    require(final.get("HZ")=="250" and final.get("HZ_250")=="y" and final.get("HZ_1000")!="y","Experimental 250 Hz configuration not resolved")
    for symbol in sorted(PROTECTED):
        require(original.get(symbol) in ("y","m"),f"Protected baseline feature missing: {symbol}")
        require(final.get(symbol)==original[symbol],f"Protected feature changed: {symbol}")
    print("Kernel profile verified: 250 Hz; protected compatibility/security features preserved.")

def verify_tag(repo):
    """Authenticate the pinned annotated tag using the distribution keyring."""
    keyring=Path("/usr/share/pacman/keyrings/archlinux.gpg")
    revoked=Path("/usr/share/pacman/keyrings/archlinux-revoked")
    require(keyring.is_file() and revoked.is_file(),"Arch public keyring unavailable")
    require(UPSTREAM_SIGNER not in revoked.read_text().upper(),"Pinned maintainer key is revoked")
    def git(*args):
        return subprocess.check_output(["/usr/bin/git","-C",str(repo),*args],timeout=15)
    require(git("rev-parse","FETCH_HEAD").decode().strip()==UPSTREAM_TAG_OBJECT,"Unexpected tag object")
    require(git("rev-parse","FETCH_HEAD^{commit}").decode().strip()==UPSTREAM_COMMIT,"Unexpected upstream commit")
    data=git("cat-file","tag",UPSTREAM_TAG_OBJECT)
    marker=b"-----BEGIN PGP SIGNATURE-----"
    require(data.count(marker)==1,"Invalid signed tag structure")
    payload,sig=data.split(marker,1)
    require(payload.startswith(("object "+UPSTREAM_COMMIT+"\n").encode()),"Signed tag target mismatch")
    with tempfile.TemporaryDirectory(prefix="ghostkernel-trust-") as tmp:
        base=Path(tmp)
        (base/"payload").write_bytes(payload)
        (base/"signature").write_bytes(marker+sig)
        subprocess.run(["/usr/bin/gpg","--batch","--dearmor","--output",str(base/"keys.gpg"),str(keyring)],check=True,timeout=15)
        result=subprocess.run(["/usr/bin/gpgv","--keyring",str(base/"keys.gpg"),"--status-fd","1",
            str(base/"signature"),str(base/"payload")],capture_output=True,text=True,timeout=15)
        require(result.returncode==0,"Upstream tag signature verification failed")
        statuses=[line.split() for line in result.stdout.splitlines() if line.startswith("[GNUPG:] ")]
        require(any(len(row)>2 and row[1]=="VALIDSIG" and row[2]==UPSTREAM_SIGNER for row in statuses),
            "Unexpected tag signer")
        require(not any(len(row)>1 and row[1] in {"REVKEYSIG","EXPKEYSIG","EXPSIG","KEYREVOKED","KEYEXPIRED","SIGEXPIRED"} for row in statuses),
            "Expired or revoked upstream signature")
    print("Pinned Arch packaging tag authenticated with distribution public keyring.")

def verify_inputs(directory):
    for name,digest in INPUTS.items():
        p=directory/name
        require(p.is_file() and not p.is_symlink(),f"Missing regular pinned input {name}")
        require(hashlib.sha256(p.read_bytes()).hexdigest()==digest,f"Pinned input digest mismatch: {name}")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    for command in ("stage","check"):
        q=sub.add_parser(command)
        q.add_argument("directory",type=Path)
    q=sub.add_parser("verify-tag")
    q.add_argument("repository",type=Path)
    q=sub.add_parser("verify-config")
    q.add_argument("base",type=Path); q.add_argument("effective",type=Path)
    args=p.parse_args()
    if args.command=="verify-tag":
        verify_tag(args.repository);return
    if args.command=="verify-config":
        verify_config(args.base,args.effective); return
    d=args.directory
    verify_inputs(d/"upstream")
    expected=transform((d/"upstream/PKGBUILD").read_text())
    if args.command=="stage":
        (d/"PKGBUILD").write_text(expected)
        (d/"config.x86_64").write_bytes((d/"upstream/config.x86_64").read_bytes())
    else:
        require((d/"PKGBUILD").read_text()==expected,"Staged recipe has changed")
        require((d/"config.x86_64").read_bytes()==(d/"upstream/config.x86_64").read_bytes(),"Staged config has changed")
    print("Pinned GhostKernel recipe and base configuration verified.")

if __name__=="__main__":
    main()
