#!/usr/bin/env python3
"""Check the first GhostOS update package and, by default, its signed database."""
import argparse
import base64
import hashlib
import re
import subprocess
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FINGERPRINT = "EC8BD28334A48E3115C43FF2925C7CC07B4B013E"
CONFIG = "usr/lib/systemd/zram-generator.conf.d/50-ghostos.conf"

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def require(condition, message):
    if not condition:
        raise ValueError(message)

def verify_package(directory):
    packages = list(directory.glob("*.pkg.tar.zst"))
    require(len(packages)==1, "Expected precisely one memory package")
    package = packages[0]
    require(package.is_file() and not package.is_symlink(), "Package must be a regular file")
    metadata = subprocess.check_output(["bsdtar","-xOf",str(package),".PKGINFO"], text=True)
    fields = {}
    for line in metadata.splitlines():
        if " = " in line:
            k,v=line.split(" = ",1)
            fields.setdefault(k,[]).append(v)
    recipe=(ROOT/"pkgbuilds/ghostos-memory/PKGBUILD").read_text()
    version=re.search(r"^pkgver=([^\n]+)$",recipe,re.M)[1]+"-"+re.search(r"^pkgrel=([^\n]+)$",recipe,re.M)[1]
    require(fields.get("pkgname")==["ghostos-memory"],"Unexpected package")
    require(fields.get("pkgver")==[version] and fields.get("arch")==["any"],"Wrong package version or architecture")
    require("zram-generator" in fields.get("depend",[]),"Missing ZRAM dependency")
    require(package.name==f"ghostos-memory-{version}-any.pkg.tar.zst","Unexpected package filename")
    contents=subprocess.check_output(["bsdtar","-xOf",str(package),CONFIG])
    require(contents==(ROOT/"pkgbuilds/ghostos-memory/50-ghostos.conf").read_bytes(),"Stale memory config")
    names=subprocess.check_output(["bsdtar","-tf",str(package)],text=True).splitlines()
    allowed={".PKGINFO",".BUILDINFO",".MTREE",CONFIG,"usr/","usr/lib/","usr/lib/systemd/","usr/lib/systemd/zram-generator.conf.d/"}
    require(set(names)<=allowed and CONFIG in names,"Unexpected package contents")
    listing=subprocess.check_output(["bsdtar","-tvf",str(package)],text=True).splitlines()
    require(all(line.startswith(("-", "d")) for line in listing),"Unexpected links or special files")
    require(not any(line.startswith("-") and ("s" in line[:10] or "t" in line[:10]) for line in listing),"Unexpected privileged file modes")
    return package

def verify_signed(directory, package):
    db=directory/"ghostos.db.tar.gz"
    dbsig=directory/"ghostos.db.tar.gz.sig"
    sig=directory/(package.name+".sig")
    for file in (db,dbsig,sig,directory/"ghostos.db",directory/"ghostos.db.sig"):
        require(file.is_file() and not file.is_symlink(),f"Missing regular signed file: {file.name}")
    require((directory/"ghostos.db").read_bytes()==db.read_bytes(),"Database alias mismatch")
    require((directory/"ghostos.db.sig").read_bytes()==dbsig.read_bytes(),"Database signature alias mismatch")
    with tempfile.TemporaryDirectory() as temp:
        ring=Path(temp)/"release.gpg"
        subprocess.run(["gpg","--batch","--dearmor","--output",str(ring),str(ROOT/"keys/ghostos-release-v2.asc")],check=True)
        for signature,artifact in ((sig,package),(dbsig,db)):
            status=subprocess.check_output(["gpgv","--keyring",str(ring),"--status-fd","1",str(signature),str(artifact)],text=True)
            require(any(line.startswith("[GNUPG:] VALIDSIG ") and line.split()[-1]==FINGERPRINT for line in status.splitlines()),"Wrong signing key")
    with tarfile.open(db,"r:gz") as archive:
        desc=[m for m in archive if m.isfile() and m.name.endswith("/desc")]
        require(len(desc)==1,"Unexpected database inventory")
        text=archive.extractfile(desc[0]).read().decode()
        fields={}
        for block in text.strip().split("\n\n"):
            lines=block.splitlines()
            fields[lines[0].strip("%")]=lines[1:]
    require(fields["NAME"]==["ghostos-memory"],"Database package mismatch")
    require(fields["FILENAME"]==[package.name],"Database filename mismatch")
    require(fields["SHA256SUM"]==[digest(package)],"Database package hash mismatch")
    require(base64.b64decode(fields["PGPSIG"][0],validate=True)==sig.read_bytes(),"Database embedded signature mismatch")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    parser.add_argument("--candidate",action="store_true",help="Check unsigned build contents only")
    args=parser.parse_args()
    try:
        package=verify_package(args.directory.resolve())
        if not args.candidate:
            verify_signed(args.directory.resolve(),package)
        print("Unsigned package contents verified." if args.candidate else "Signed repository verified against the project release key.")
    except (OSError,ValueError,KeyError,subprocess.CalledProcessError) as exc:
        parser.exit(1,f"Verification failed: {exc}\n")
if __name__=="__main__":
    main()
