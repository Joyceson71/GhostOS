#!/usr/bin/env python3
"""Verify signed local repository inventory and package-to-source consistency."""
import base64
import hashlib
from pathlib import Path
import subprocess
import tarfile
import sys

root=Path(__file__).resolve().parents[1]
repo=Path(sys.argv[1]) if len(sys.argv)>1 else root/"repo/x86_64"

def verify_alias(directory,name,canonical):
    """Pacman fetches the short name; refuse mismatched or external aliases."""
    path=directory/name
    target=directory/canonical
    if not target.is_file() or target.is_symlink():
        raise ValueError("Missing regular repository file: "+canonical)
    if path.is_symlink() and path.readlink()!=Path(canonical):
        raise ValueError("Unexpected repository alias target: "+name)
    if not path.is_file() or path.read_bytes()!=target.read_bytes():
        raise ValueError("Repository alias does not match signed archive: "+name)

def verify_aliases(directory):
    for name,canonical in (("ghostos.db","ghostos.db.tar.gz"),
                           ("ghostos.db.sig","ghostos.db.tar.gz.sig")):
        verify_alias(directory,name,canonical)

def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()
def verify_inventory(repo):
    verify_aliases(repo)
    entries={}
    with tarfile.open(repo/"ghostos.db.tar.gz","r:gz") as db:
        for member in db:
            if not member.isfile() or not member.name.endswith("/desc"):
                continue
            raw=db.extractfile(member).read().decode()
            fields={}
            for section in raw.strip().split("\n\n"):
                lines=section.splitlines()
                fields[lines[0].strip("%")]=lines[1:]
            name,filename=fields["NAME"][0],fields["FILENAME"][0]
            assert name not in entries, f"Duplicate package {name}"
            assert Path(filename).name==filename and filename.endswith(".pkg.tar.zst")
            path=repo/filename
            assert path.is_file() and not path.is_symlink()
            assert digest(path)==fields["SHA256SUM"][0], f"Database digest mismatch: {filename}"
            assert base64.b64decode(fields["PGPSIG"][0],validate=True)==Path(str(path)+".sig").read_bytes(), f"Database signature mismatch: {filename}"
            entries[name]=filename
    assert set(entries)=={"calamares","ghostctl","ghostos-memory","linux-ghostos"}, "Unexpected custom package inventory"
    assert set(entries.values())=={p.name for p in repo.glob("*.pkg.tar.zst")}, "Local repo inventory differs from its database"
    assert entries["linux-ghostos"]=="linux-ghostos-7.3.7.arch1-1.1-x86_64.pkg.tar.zst" and digest(repo/entries["linux-ghostos"])=="86258e4680666bd06c4a5d9554f660ce16047b48e3225fb21a3e57e31047cac8", "Unexpected GhostKernel candidate"
    binary=subprocess.check_output(["bsdtar","-xOf",str(repo/entries["ghostctl"]),"usr/bin/ghostctl"])
    assert binary==(root/"tools/ghostctl").read_bytes(),"Signed ghostctl package is stale; rebuild and sign it"
    fs=subprocess.check_output(["bsdtar","-xOf",str(repo/entries["ghostctl"]),"usr/bin/ghost-fs"])
    assert fs==(root/"tools/ghost-fs").read_bytes(),"Signed ghost-fs is stale"
    security=subprocess.check_output(["bsdtar","-xOf",str(repo/entries["ghostctl"]),"usr/bin/ghost-security"])
    assert security==(root/"tools/ghost-security").read_bytes(),"Signed ghost-security is stale"
    boot=subprocess.check_output(["bsdtar","-xOf",str(repo/entries["ghostctl"]),"usr/bin/ghost-boot"])
    assert boot==(root/"tools/ghost-boot").read_bytes(),"Signed ghost-boot is stale"
    privilege=subprocess.check_output(["bsdtar","-xOf",str(repo/entries["ghostctl"]),"usr/bin/ghost"])
    assert privilege==(root/"tools/ghost").read_bytes(),"Signed ghost wrapper is stale"
    print(f"Signed repository inventory verified: {len(entries)} packages; ghostctl matches source.")

    config=subprocess.check_output(["bsdtar","-xOf",str(repo/entries["ghostos-memory"]),"usr/lib/systemd/zram-generator.conf.d/50-ghostos.conf"])
    assert config==(root/"pkgbuilds/ghostos-memory/50-ghostos.conf").read_bytes(),"Signed memory package is stale; rebuild and sign it"

if __name__=="__main__":
    verify_inventory(repo)
