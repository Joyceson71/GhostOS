#!/usr/bin/env python3
"""Check GhostOS update packages and, by default, its signed database."""
import argparse
import base64
import hashlib
import re
import shlex
import importlib.util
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

def desktop_inventory():
    spec=importlib.util.spec_from_file_location("desktop_package",ROOT/"scripts/desktop-package.py")
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.inventory(ROOT)

def verify_packages(directory):
    paths=list(directory.glob("*.pkg.tar.zst"))
    expected={
        "ghostos-memory": {Path(CONFIG): (ROOT/"pkgbuilds/ghostos-memory/50-ghostos.conf",0o644)},
        "ghostos-desktop": desktop_inventory(),
        "ghostctl": {Path("usr/bin")/name: (ROOT/"tools"/name,0o755) for name in ("ghostctl","ghost-fs","ghost-security","ghost-boot","ghost")},
    }
    require(len(paths)==len(expected),"Expected exactly the memory, desktop and core packages")
    packages={}
    for package in paths:
        require(package.is_file() and not package.is_symlink(),"Package must be a regular file")
        metadata=subprocess.check_output(["bsdtar","-xOf",str(package),".PKGINFO"],text=True)
        fields={}
        for line in metadata.splitlines():
            if " = " in line:
                k,v=line.split(" = ",1)
                fields.setdefault(k,[]).append(v)
        names=fields.get("pkgname",[])
        require(len(names)==1 and names[0] in expected and names[0] not in packages,"Unexpected or duplicate package")
        name=names[0]
        recipe=(ROOT/"pkgbuilds"/name/"PKGBUILD").read_text()
        version=re.search(r"^pkgver=([^\n]+)$",recipe,re.M)[1]+"-"+re.search(r"^pkgrel=([^\n]+)$",recipe,re.M)[1]
        deps=shlex.split(re.search(r"^depends=\(([^\n]*)\)$",recipe,re.M)[1])
        require(fields.get("pkgver")==[version] and fields.get("arch")==["any"],"Wrong package version or architecture")
        require(sorted(fields.get("depend",[]))==sorted(deps),"Unexpected dependencies")
        require(package.name==f"{name}-{version}-any.pkg.tar.zst","Unexpected package filename")
        files=expected[name]
        allowed={".PKGINFO",".BUILDINFO",".MTREE",*(str(f) for f in files)}
        for file in files:
            allowed.update(str(d)+"/" for d in file.parents if d!=Path("."))
        members=subprocess.check_output(["bsdtar","-tf",str(package)],text=True).splitlines()
        require(len(members)==len(set(members)) and set(members)<=allowed and set(map(str,files))<=set(members),"Unexpected package contents")
        listing=subprocess.check_output(["bsdtar","--numeric-owner","-tvf",str(package)],text=True).splitlines()
        require(all(line.startswith(("-", "d")) for line in listing),"Unexpected links or special files")
        for line in listing:
            require(line.split()[2:4]==["0","0"],"Unexpected file owner")
            require(not any(c in line[:10] for c in "sStT"),"Unexpected privileged file modes")
            require(line[:10] in ("-rw-r--r--","-rwxr-xr-x","drwxr-xr-x"),"Unexpected writable or executable mode")
        modes={line.rsplit(" ",1)[-1]:line[:10] for line in listing}
        for relative,(source,mode) in files.items():
            require(modes.get(str(relative))==("-rwxr-xr-x" if mode==0o755 else "-rw-r--r--"),f"Wrong mode: {relative}")
            contents=subprocess.check_output(["bsdtar","-xOf",str(package),str(relative)])
            require(contents==source.read_bytes(),f"Stale packaged file: {relative}")
        packages[name]=package
    return packages

def verify_signed(directory, packages):
    db=directory/"ghostos.db.tar.gz"
    dbsig=directory/"ghostos.db.tar.gz.sig"
    signatures={name:directory/(package.name+".sig") for name,package in packages.items()}
    for file in (db,dbsig,*signatures.values(),directory/"ghostos.db",directory/"ghostos.db.sig"):
        require(file.is_file() and not file.is_symlink(),f"Missing regular signed file: {file.name}")
    require((directory/"ghostos.db").read_bytes()==db.read_bytes(),"Database alias mismatch")
    require((directory/"ghostos.db.sig").read_bytes()==dbsig.read_bytes(),"Database signature alias mismatch")
    with tempfile.TemporaryDirectory() as temp:
        ring=Path(temp)/"release.gpg"
        subprocess.run(["gpg","--batch","--dearmor","--output",str(ring),str(ROOT/"keys/ghostos-release-v2.asc")],check=True)
        for signature,artifact in [(dbsig,db),*((signatures[name],package) for name,package in packages.items())]:
            status=subprocess.check_output(["gpgv","--keyring",str(ring),"--status-fd","1",str(signature),str(artifact)],text=True)
            require(any(line.startswith("[GNUPG:] VALIDSIG ") and line.split()[-1]==FINGERPRINT for line in status.splitlines()),"Wrong signing key")
    with tarfile.open(db,"r:gz") as archive:
        desc=[m for m in archive if m.isfile() and m.name.endswith("/desc")]
        require(len(desc)==len(packages),"Unexpected database inventory")
        seen=set()
        for member in desc:
            text=archive.extractfile(member).read().decode()
            fields={}
            for block in text.strip().split("\n\n"):
                lines=block.splitlines()
                fields[lines[0].strip("%")]=lines[1:]
            name=fields["NAME"][0]
            require(name in packages and name not in seen,"Unexpected database package")
            seen.add(name)
            package=packages[name]
            require(fields["FILENAME"]==[package.name],"Database filename mismatch")
            require(fields["SHA256SUM"]==[digest(package)],"Database package hash mismatch")
            require(base64.b64decode(fields["PGPSIG"][0],validate=True)==signatures[name].read_bytes(),"Database embedded signature mismatch")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    parser.add_argument("--candidate",action="store_true",help="Check unsigned build contents only")
    args=parser.parse_args()
    try:
        packages=verify_packages(args.directory.resolve())
        if not args.candidate:
            verify_signed(args.directory.resolve(),packages)
        print("Unsigned memory, desktop and core package contents verified." if args.candidate else "Signed repository verified against the project release key.")
    except (OSError,ValueError,KeyError,subprocess.CalledProcessError) as exc:
        parser.exit(1,f"Verification failed: {exc}\n")
if __name__=="__main__":
    main()
