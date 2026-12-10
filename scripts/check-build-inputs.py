#!/usr/bin/env python3
"""Validate build inputs without using the host's installed package databases."""
from pathlib import Path
import hashlib
import re
import subprocess

root=Path(__file__).resolve().parents[1]
profile=root/"iso/ghostos"
def names(path):
    return [line.split("#",1)[0].strip() for line in path.read_text().splitlines()
            if line.split("#",1)[0].strip()]
packages=names(profile/"packages.x86_64")
assert len(packages)==len(set(packages)), "Duplicate package entries in profile"
assert all(re.fullmatch(r"[a-zA-Z0-9@._+-]+",p) for p in packages), "Invalid package name"
for path in [root/"packages"/(name+".txt") for name in ("desktop","development","system","security")]:
    missing=set(names(path))-set(packages)
    assert not missing, f"{path.name}: missing from profile: {sorted(missing)}"
assert {"calamares","ghostctl","ghostos-memory","zram-generator","linux","linux-ghostos","grub","sudo","mkinitcpio","e2fsprogs","dosfstools"} <= set(packages)
assert "virtualbox-guest-utils-nox" not in packages
assert {"bubblewrap","espeak-ng","libpulse"} <= set(packages), "Missing Luna sandbox or basic offline audio provider"
assert "ollama" not in packages, "Ollama and model provisioning remain explicit optional setup"
optional=names(root/"packages/security-extra.txt")
assert len(optional)==len(set(optional)) and not (set(optional)&set(packages)), "Optional security tools must remain opt-in"
assert all(re.fullmatch(r"[a-zA-Z0-9@._+-]+",p) for p in optional)
conf=(profile/"pacman.conf").read_text()
assert not re.search(r"^\s*Server\s*=\s*file://",conf,re.M), "Host-specific repo leaked into profile"
assert not re.search(r"^\s*SigLevel\s*=.*(?:Never|TrustAll)",conf,re.M), "Insecure package trust"
# The custom package is a separately signed build input. Detect stale source
# hashes before requesting new signatures, without requiring a private key.
recipe=root/"pkgbuilds/ghostctl/PKGBUILD"
expected=re.findall(r"'([0-9a-f]{64})'",re.search(r"sha256sums=\(([^\n]+)\)",recipe.read_text())[1])
actual=[hashlib.sha256((recipe.parent/name).read_bytes()).hexdigest() for name in ("ghostctl","ghost-fs","ghost-security","ghost-boot","ghost")]
assert expected==actual,"ghostctl recipe source checksum mismatch"
# The AUR recipe must be pinned in the superproject; source checks do not
# download or execute an arbitrary remote packaging script.
entry=subprocess.check_output(["git","ls-files","-s","pkgbuilds/calamares"],cwd=root,text=True)
assert re.fullmatch(r"160000 [0-9a-f]{40} 0\tpkgbuilds/calamares\n",entry), "Missing pinned Calamares recipe"
print(f"Build inputs valid: {len(packages)} unique requested packages; custom recipe checksum and pin verified.")

mem=root/"pkgbuilds/ghostos-memory"
assert re.search(r"sha256sums=\('([0-9a-f]{64})'\)",(mem/"PKGBUILD").read_text())[1]==hashlib.sha256((mem/"50-ghostos.conf").read_bytes()).hexdigest(),"ghostos-memory checksum mismatch"
