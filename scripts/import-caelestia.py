#!/usr/bin/env python3
"""Import pinned and upstream-verified Caelestia packages into a staged local repo.

Uses the existing project signing key through GnuPG. Never installs packages
on the build host, modifies its trust database, or adds a third-party mirror.
"""
import hashlib,json,os,shutil,subprocess,tempfile,time
from pathlib import Path
root=Path(__file__).resolve().parents[1]
repo=root/"repo/x86_64"
vendor=root/"testing/caelestia-vendor"
manifest=json.loads((root/"packages/vendor/caelestia.json").read_text())
key="EC8BD28334A48E3115C43FF2925C7CC07B4B013E"
upstream="67BF8CA6DA181643C9723B4ED6C9442437365605"
def digest(p):
    with p.open("rb") as stream:return hashlib.file_digest(stream,"sha256").hexdigest()
def run(args,**kwargs):
    return subprocess.run([str(x) for x in args],check=True,**kwargs)
# Work on a copy; preserve the original repo if signature or database generation fails.
stage=Path(tempfile.mkdtemp(prefix="signed-repo-",dir=vendor))/"x86_64"
shutil.copytree(repo,stage,symlinks=True)
keyring=stage.parent/"upstream.gpg"
run(["gpg","--batch","--dearmor","--output",keyring,"/usr/share/pacman/keyrings/chaotic.gpg"])
revoked=set(Path("/usr/share/pacman/keyrings/chaotic-revoked").read_text().split())
packages=[]
for item in manifest:
    filename=item["filename"]
    assert Path(filename).name==filename and filename.endswith(".pkg.tar.zst")
    source=vendor/filename;sig=vendor/(filename+".upstream.sig")
    assert digest(source)==item["sha256"] and digest(sig)==item["upstream_signature_sha256"]
    result=run(["gpgv","--keyring",keyring,"--status-fd","1",sig,source],capture_output=True,text=True)
    status=[s.split() for s in result.stdout.splitlines() if s.startswith("[GNUPG:] VALIDSIG ")]
    assert len(status)==1 and status[0][2]==item["signer"] and status[0][-1]==upstream==item["primary_key"]
    assert upstream not in revoked and status[0][2] not in revoked
    p=stage/filename
    shutil.copy2(source,p)
    run(["gpg","--batch","--yes","--local-user",key,"--detach-sign","--output",str(p)+".sig",p])
    packages.append(p)
    print("Verified and project-signed",item["name"],item["version"],flush=True)
run(["repo-add","--verify","--include-sigs","--sign","--key",key,stage/"ghostos.db.tar.gz",*packages])
# Independently verify all signed files against the repository's public key.
project=stage.parent/"project.gpg"
run(["gpg","--batch","--dearmor","--output",project,root/"keys/ghostos-release-v2.asc"])
for p in [stage/"ghostos.db.tar.gz",*sorted(stage.glob("*.pkg.tar.zst"))]:
    run(["gpgv","--keyring",project,str(p)+".sig",p])
backup=vendor/("previous-repo-"+str(time.time_ns()))
repo.rename(backup)
try:stage.rename(repo)
except BaseException:
    backup.rename(repo)
    raise
try:run(["python",root/"scripts/check-local-repo.py"])
except BaseException:
    repo.rename(stage);backup.rename(repo)
    raise
print("Local repository upgraded; previous repository retained:",backup,flush=True)
