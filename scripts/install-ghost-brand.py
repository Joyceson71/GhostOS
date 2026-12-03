#!/usr/bin/python
"""Install only GhostOS branding assets, with backup and rollback on handled errors."""
import os
from pathlib import Path
import shutil
import stat
import tempfile
import fcntl
import signal

REPO=Path(__file__).resolve().parents[1]

def files(repo):
    brand=repo/"branding"
    result={
        "usr/share/pixmaps/ghostos.svg":brand/"identity/logo.svg",
        "usr/share/ghostos/branding/logo.txt":repo/"config/fastfetch/ghostos.txt",
        "usr/share/sddm/themes/ghostos/logo.png":brand/"sddm/ghostos/logo.png",
        "usr/share/plymouth/themes/ghostos/logo.png":brand/"plymouth/ghostos/logo.png",
    }
    for component, names in (("sddm", ("Main.qml","celestial.png","celestial-emblem.png","visitor.png")), ("plymouth", ("ghostos.script","celestial-emblem.png","visitor.png","track.png","progress.png"))):
        for name in names:
            result[f"usr/share/{component}/themes/ghostos/{name}"]=brand/component/"ghostos"/name
    for name in ("background.png","theme.txt","celestial-emblem.png",*(f"{prefix}_{slice}.png" for prefix in ("panel","select","scroll_track","scroll_thumb") for slice in ("nw","n","ne","w","c","e","sw","s","se"))):
        result["usr/share/grub/themes/obsidian/"+name]=brand/"grub/obsidian"/name
    for name in ("index.theme",*("cursors/"+n for n in ("left_ptr","default","arrow","top_left_arrow"))):
        result["usr/share/icons/GhostOS/"+name]=brand/"cursors/GhostOS"/name
    return result

def safe_directory(root,path,create=False):
    for part in reversed(tuple(path.parents)):
        if part==root or not part.is_relative_to(root):
            continue
        if not part.exists() and create:
            part.mkdir(mode=0o755)
        check_dir(part)
    if not path.exists() and create:
        path.mkdir(mode=0o755)
    check_dir(path)

def check_dir(p):
    st=p.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.geteuid() or st.st_mode&0o022:
        raise ValueError(f"Unsafe directory: {p}")

def check_file(p):
    st=p.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_uid!=os.geteuid() or st.st_mode&0o022:
        raise ValueError(f"Unsafe destination: {p}")
    return st

def write_file(p,data,mode,gid):
    fd,name=tempfile.mkstemp(prefix=".ghost-brand-",dir=p.parent)
    tmp=Path(name)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chown(tmp,-1,gid)
        tmp.chmod(mode)
        os.replace(tmp,p)
    finally:
        tmp.unlink(missing_ok=True)

def deploy(root,repo,writer=write_file):
    # Caller supplies only trusted paths; root entrypoint uses fixed /.
    targets={k:v.read_bytes() for k,v in files(repo).items()}
    # Refuse the incompatible packed PNG encoding before touching installed files.
    for name,data in targets.items():
        if name.startswith("usr/share/grub/themes/") and name.endswith(".png"):
            if (data[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
                    or data[24] != 8 or data[25] not in (2,6)
                    or data[26:29] != bytes(3)):
                raise ValueError(f"Unsafe GRUB PNG encoding: {name}")
    if any(not v for v in targets.values()):
        raise ValueError("Empty branding source")
    targets["etc/sddm.conf.d/98-ghostos-cursor.conf"]=b"[Theme]\nCursorTheme=GhostOS\nCursorSize=24\n"
    # Update the session wrapper only if it is the known original or new version.
    session="usr/local/bin/ghostos-session"
    p=root/session
    new=(repo/"iso/ghostos/airootfs"/session).read_bytes()
    begin=new.index(b"# Set the theme before the compositor starts.")
    end=new.index(b'case "$(systemd-detect-virt',begin)
    if p.exists() or p.is_symlink():
        safe_directory(root,p.parent)
        check_file(p)
    if p.is_file() and p.read_bytes() in (new,new[:begin]+new[end:]):
        targets[session]=new
    else:
        print("Preserving custom or missing session wrapper; merge cursor settings manually.")
    backups=root/"var/backups"
    safe_directory(root,backups,True)
    lock=backups/".ghost-brand.lock"
    fd=os.open(lock,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        check_file(lock)
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        original={}
        for name in targets:
            p=root/name
            safe_directory(root,p.parent,True)
            if p.exists() or p.is_symlink():
                st=check_file(p)
                original[name]=(p.read_bytes(),stat.S_IMODE(st.st_mode),st.st_gid)
            else:
                original[name]=None
        backup=Path(tempfile.mkdtemp(prefix="ghost-brand-",dir=backups))
        for name,value in original.items():
            if value is not None:
                dest=backup/name
                dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(root/name,dest)
        (backup/"paths.txt").write_text("\n".join(("existing " if original[n] else "new ")+n for n in targets)+"\n")
        changed=[]
        try:
            for name,data in targets.items():
                p=root/name
                old=original[name]
                if old is not None and old[0]==data:
                    continue
                changed.append(name)
                writer(p,data,0o755 if name==session else 0o644,old[2] if old else os.getegid())
            for name,data in targets.items():
                if (root/name).read_bytes()!=data:
                    raise ValueError(f"Read-back failed: {name}")
        except BaseException:
            # A second terminal signal must not interrupt the restoration.
            old_handlers={sig:signal.signal(sig,signal.SIG_IGN) for sig in (signal.SIGTERM,signal.SIGINT)}
            try:
                restore_changed(root,changed,original)
            finally:
                for sig,handler in old_handlers.items():
                    signal.signal(sig,handler)
            print(f"Update failed; original files retained in {backup}")
            raise
        print(f"Branding verified: {len(targets)} assets; {len(changed)} updated.")
        print(f"Backup: {backup}")
        return backup
    finally:
        os.close(fd)

def restore_changed(root,changed,original):
    failed=[]
    for name in reversed(changed):
        old=original[name]
        try:
            if old is None:
                (root/name).unlink(missing_ok=True)
            else:
                write_file(root/name,*old)
        except OSError as exc:
            failed.append(name)
            print(f"Rollback failed for {name}: {exc}")
    if failed:
        print("Manual recovery from backup required: "+", ".join(failed))

def interrupted(signum,frame):
    raise InterruptedError(f"Interrupted by signal {signum}")

if __name__=="__main__":
    if os.geteuid()!=0:
        raise SystemExit("Administrator access required. Run the reviewed script with ghost or sudo.")
    if Path("/etc/ghostos-install-state").read_text().strip()!="installed" or Path("/run/archiso/bootmnt").exists():
        raise SystemExit("Installed GhostOS required.")
    signal.signal(signal.SIGTERM,interrupted)
    deploy(Path("/"),REPO)
    print("No boot files, sudo policy, passwords or services changed. Plymouth needs a separately validated initramfs rebuild.")
