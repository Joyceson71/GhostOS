#!/usr/bin/python
"""Shorten the installed GhostOS GRUB countdown without changing boot entries."""
import fcntl
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import tempfile

def safe_dir(p):
    for part in (p,*p.parents):
        st=part.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.geteuid() or st.st_mode&0o022:
            raise ValueError(f"Unsafe directory: {part}")

def safe_file(p):
    st=p.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.geteuid() or st.st_nlink!=1 or st.st_mode&0o022:
        raise ValueError(f"Unsafe file: {p}")
    return st

def shorten(text):
    pattern=r"(?m)^\s*(?:export\s+)?GRUB_TIMEOUT\s*=.*$"
    matches=list(re.finditer(pattern,text))
    if len(matches)!=1 or matches[0].group().strip() not in ("GRUB_TIMEOUT=8","GRUB_TIMEOUT=3"):
        raise ValueError("Expected one stock timeout (8 or 3); review custom configuration manually")
    if len(re.findall(r"(?m)^\s*(?:export\s+)?GRUB_TIMEOUT_STYLE\s*=.*$",text))!=1 or not re.search(r"(?m)^GRUB_TIMEOUT_STYLE=menu$",text):
        raise ValueError("Expected visible menu")
    return re.sub(r"(?m)^GRUB_TIMEOUT=8$","GRUB_TIMEOUT=3",text)

def boot_lines(text):
    # Compare real menu labels, kernel commands and initrd commands, not timeout logic.
    return [line.strip() for line in text.splitlines() if re.match(r"\s*(?:menuentry|submenu|linux(?:efi|16)?|initrd(?:efi|16)?)\s",line)]

# Match the exact menu-mode block emitted by GRUB's 00_header, including
# its fallback for older GRUB versions. Do not edit arbitrary timeout values
# or regenerate the menu, which can discover newly installed boot entries.
TIMEOUT_BLOCK = re.compile(
    r"(?m)^if \[ x\$feature_timeout_style = xy \] ; then\n"
    r"  set timeout_style=menu\n"
    r"  set timeout=(?P<seconds>8|3)\n"
    r"# Fallback normal timeout code in case the timeout_style feature is\n"
    r"# unavailable\.\n"
    r"else\n"
    r"  set timeout=(?P=seconds)\n"
    r"fi$"
)

def shorten_config(text):
    begin = "### BEGIN /etc/grub.d/00_header ###"
    end = "### END /etc/grub.d/00_header ###"
    if text.count(begin) != 1 or text.count(end) != 1:
        raise ValueError("Expected one generated GRUB header; review configuration manually")
    a = text.index(begin)
    b = text.index(end)
    if b <= a:
        raise ValueError("Invalid GRUB header")
    header = text[a:b]
    matches = list(TIMEOUT_BLOCK.finditer(header))
    if len(matches) != 1 or len(list(TIMEOUT_BLOCK.finditer(text))) != 1:
        raise ValueError("Expected one stock visible-menu timeout block; review configuration manually")
    match = matches[0]
    revised = match.group().replace("set timeout=8", "set timeout=3")
    return text[:a + match.start()] + revised + text[a + match.end():]

def validate_candidate(old,new):
    entries=boot_lines(old)
    if not entries or boot_lines(new)!=entries:
        raise ValueError("Boot entries or kernel/initrd arguments changed; refusing replacement")
    if not any("vmlinuz-linux" in line and "root=" in line for line in entries):
        raise ValueError("Stock kernel entry missing")
    if not any("systemd.unit=multi-user.target" in line for line in entries):
        raise ValueError("Recovery entry missing")
    if new != shorten_config(old):
        raise ValueError("Candidate differs outside the recognized timeout block")
    if shorten_config(new)!=new:
        raise ValueError("Generated three-second visible menu not found")

def atomic(path,data,st):
    fd,name=tempfile.mkstemp(prefix=".ghost-fastboot-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        os.chown(name,st.st_uid,st.st_gid)
        os.chmod(name,stat.S_IMODE(st.st_mode))
        os.replace(name,path)
    finally:
        Path(name).unlink(missing_ok=True)

def run(*args):
    subprocess.run(args,check=True,timeout=120,env=dict(os.environ,PATH="/usr/bin:/bin",LC_ALL="C"))

def deploy(root,runner=run):
    defaults=root/"etc/default/grub"
    config=root/"boot/grub/grub.cfg"
    backups=root/"var/backups"
    # Real system paths must be root-owned. The fixture passes a private temporary root.
    for p in (defaults.parent,config.parent,backups):
        if root==Path("/"):
            safe_dir(p)
        else:
            for part in (p,*p.parents):
                if not part.is_relative_to(root): break
                st=part.lstat()
                if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.geteuid() or st.st_mode&0o022:
                    raise ValueError(f"Unsafe fixture directory: {part}")
    lock=backups/".ghostos-obsidian.lock"
    fd=os.open(lock,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        safe_file(lock)
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        ds,cs=safe_file(defaults),safe_file(config)
        original=defaults.read_bytes()
        old_cfg=config.read_bytes()
        revised=shorten(original.decode()).encode()
        new=shorten_config(old_cfg.decode()).encode()
        validate_candidate(old_cfg.decode(),new.decode())
        # Preserve every byte outside the known timeout assignments.
        # A mismatched or customized header fails closed before any write.
        runner("/usr/bin/grub-script-check",str(config))
        if revised==original and new==old_cfg:
            print("Three-second GRUB menu already configured. No changes made.")
            return None
        backup=Path(tempfile.mkdtemp(prefix="ghostos-fastboot.",dir=backups))
        shutil.copy2(defaults,backup/"grub.defaults")
        shutil.copy2(config,backup/"grub.cfg")
        changed_defaults=changed_cfg=False
        try:
            with tempfile.TemporaryDirectory(prefix=".ghost-fastboot-",dir=config.parent) as tmp:
                candidate=Path(tmp)/"grub.cfg"
                atomic(candidate,new,cs)
                safe_file(candidate)
                runner("/usr/bin/grub-script-check",str(candidate))
                validate_candidate(old_cfg.decode(),candidate.read_bytes().decode())
                if candidate.read_bytes()!=new or defaults.read_bytes()!=original or config.read_bytes()!=old_cfg:
                    raise ValueError("GRUB files changed during validation; refusing replacement")
                changed_defaults=True
                atomic(defaults,revised,ds)
                changed_cfg=True
                atomic(config,new,cs)
                runner("/usr/bin/grub-script-check",str(config))
        except BaseException:
            for sig in (signal.SIGINT,signal.SIGTERM):
                signal.signal(sig,signal.SIG_IGN)
            try:
                if changed_cfg: atomic(config,old_cfg,cs)
                if changed_defaults: atomic(defaults,original,ds)
            finally:
                print("Update failed; original backups:",backup)
            raise
        print("Three-second GRUB menu configured. Boot entries unchanged.")
        print("Backup:",backup)
        return backup
    finally:
        os.close(fd)

def interrupted(signum,frame):
    raise InterruptedError(f"Interrupted by signal {signum}")

if __name__=="__main__":
    if os.geteuid()!=0:
        raise SystemExit("Administrator access required; use ghost or sudo.")
    if Path("/etc/ghostos-install-state").read_text().strip()!="installed" or Path("/run/archiso/bootmnt").exists():
        raise SystemExit("Installed GhostOS required.")
    signal.signal(signal.SIGTERM,interrupted)
    try:
        backup=deploy(Path("/"))
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        raise SystemExit("Fastboot refused: "+str(exc))
    if backup is not None:
        print("Reboot manually after saving your work; no kernel or service changes made.")
