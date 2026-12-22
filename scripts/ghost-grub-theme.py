#!/usr/bin/python
"""Stage or activate Visitor without changing kernels, EFI entries or other themes."""
import argparse
import fcntl
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import tempfile

# The caller explicitly runs this trusted checkout as administrator.
REPO = Path(__file__).resolve().parents[1]
MARKER = "# GHOSTOS VISITOR MANAGED MENU"
PREVIEW = """
# GHOSTOS VISITOR MANAGED MENU
menuentry 'Preview Luna OS graphical menu' --id ghostos-visitor-preview {
    configfile "$prefix/ghostos-visitor.cfg"
    unset theme
    terminal_output console
}
"""
GRAPHICS = """
# GHOSTOS VISITOR MANAGED MENU
unset theme
# Decode the actual background in GRUB before selecting the graphical theme.
# If video, font, or PNG setup fails, retain the original text boot entries.
set gfxmode=1280x720,1024x768,800x600,auto
set gfxterm_font="GhostOS Regular 16"
insmod all_video
insmod gfxterm
insmod gfxmenu
insmod png
insmod gfxterm_background
if loadfont "$prefix/ghostos-visitor/ghostos-20.pf2"; then
    if loadfont "$prefix/ghostos-visitor/ghostos-16.pf2"; then
        if loadfont "$prefix/ghostos-visitor/ghostos-32.pf2"; then
            if terminal_output gfxterm; then
                if background_image "$prefix/ghostos-visitor/background.png"; then
                    set theme="$prefix/ghostos-visitor/theme.txt"
                    export theme
                else
                    unset theme
                    terminal_output console
                fi
            else
                terminal_output console
            fi
        fi
    fi
fi
menuentry 'Return to plain-text boot menu' --id ghostos-visitor-console {
    unset theme
    terminal_output console
    configfile "$prefix/ghostos-text.cfg"
}
"""

def safe_dir(path, root):
    for p in (path, *path.parents):
        if not p.is_relative_to(root):
            break
        st = p.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.geteuid() or st.st_mode & 0o022:
            raise ValueError(f"Unsafe directory: {p}")

def safe_file(path):
    st = path.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid() or st.st_nlink != 1 or st.st_mode & 0o022:
        raise ValueError(f"Unsafe file: {path}")
    return st

def atomic(path, data, mode=0o600):
    fd, name = tempfile.mkstemp(prefix=".ghost-visitor-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(name, mode)
        os.replace(name, path)
        dfd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    finally:
        Path(name).unlink(missing_ok=True)

def read(path):
    safe_file(path)
    return path.read_bytes()

def assets(repo):
    theme = repo / "branding/grub/obsidian"
    names = ["theme.txt", "background.png", "ghostos-16.pf2", "ghostos-20.pf2", "ghostos-32.pf2"]
    names += ["select_" + suffix + ".png" for suffix in ("nw","n","ne","w","c","e","sw","s","se")]
    result = {}
    for name in names:
        data = (theme / name).read_bytes()
        if not data:
            raise ValueError(f"Empty theme asset: {name}")
        if name.endswith(".png") and (len(data) < 33 or data[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
                or data[24] != 8 or data[25] not in ((2,) if name == "background.png" else (2,6))
                or data[26:29] != bytes(3)):
            raise ValueError(f"Unsafe PNG encoding: {name}")
        result[name] = data
    return result

def variants(base):
    text = base.decode()
    if MARKER in text or re.search(r"(?m)^\s*set theme=", text):
        raise ValueError("Start with the recovered plain-text configuration")
    if not re.search(r"(?m)^\s*terminal_output console\s*$", text):
        raise ValueError("Expected explicit console output")
    if not re.search(r"(?m)^\s*linux(?:efi)?\s+.*vmlinuz-linux.*root=", text):
        raise ValueError("No installed Linux kernel/root entry")
    # Keep all original boot entries, root arguments and timeout logic verbatim.
    return ((text + "\n" + PREVIEW).encode(),
            (text + "\n" + GRAPHICS + "\nset timeout=-1\n").encode(),
            (text + "\n" + GRAPHICS).encode())

def check(path):
    subprocess.run(["/usr/bin/grub-script-check", str(path)], check=True, timeout=20)

def deploy(root, repo, action, checker=check):
    grub = root / "boot/grub"
    safe_dir(grub, root)
    active = grub / "grub.cfg"
    plain = grub / "ghostos-text.cfg"
    preview = grub / "ghostos-visitor.cfg"
    art = grub / "ghostos-visitor"
    lock = grub / ".ghostos-visitor.lock"
    fd = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        safe_file(lock)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        old = read(active)
        mode = stat.S_IMODE(active.stat().st_mode)
        checker(active)
        if action == "stage":
            if MARKER.encode() in old:
                base = read(plain)
                staged, trial, full = variants(base)
                if old != staged:
                    raise ValueError("Menu already activated or changed; restore before restaging")
                if read(preview) != trial:
                    raise ValueError("Staged preview changed; restore before restaging")
                safe_dir(art, root)
                for name, content in assets(repo).items():
                    if read(art / name) != content:
                        raise ValueError("Staged asset changed: " + name + "; restore before restaging")
                checker(plain)
                checker(preview)
                print("Preview already staged and verified; no files changed.")
                return action
            base = old
            staged, trial, full = variants(base)
            data = assets(repo)
            if not art.exists():
                art.mkdir(mode=0o755)
            safe_dir(art, root)
            for name, content in data.items():
                p = art / name
                if p.exists() or p.is_symlink():
                    safe_file(p)
                atomic(p, content, 0o644)
            for p, content in ((plain, base), (preview, trial)):
                if p.exists() or p.is_symlink():
                    safe_file(p)
                atomic(p, content)
                checker(p)
            new = staged
        else:
            base = read(plain)
            staged, trial, full = variants(base)
            if action == "restore" and old == base:
                print("Original console menu already restored; no files changed.")
                return action
            if old not in (staged, full):
                raise ValueError("Active menu changed outside this tool; refusing stale backup")
            if action == "activate":
                if old != staged or read(preview) != trial:
                    raise ValueError("Stage and test the preview first")
                for name, content in assets(repo).items():
                    if read(art / name) != content:
                        raise ValueError(f"Staged asset differs: {name}")
                new = full
            else:
                new = base
        # Validate a candidate before making any active configuration change.
        with tempfile.TemporaryDirectory(prefix=".ghost-visitor-check-", dir=grub) as td:
            candidate = Path(td) / "grub.cfg"
            atomic(candidate, new, mode)
            checker(candidate)
        try:
            atomic(active, new, mode)
            checker(active)
        except BaseException:
            handlers = {sig: signal.signal(sig, signal.SIG_IGN)
                        for sig in (signal.SIGTERM, signal.SIGINT)}
            try:
                atomic(active, old, mode)
            finally:
                for sig, handler in handlers.items():
                    signal.signal(sig, handler)
            raise
        return action
    finally:
        os.close(fd)

def interrupted(signum, frame):
    raise InterruptedError(f"Interrupted by signal {signum}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("stage", "activate", "restore"))
    parser.add_argument("--preview-tested", action="store_true",
                        help="Confirm the preview booted Linux successfully on this machine")
    args = parser.parse_args()
    if args.action == "activate" and not args.preview_tested:
        parser.error("Activate only after a successful hardware preview")
    if os.geteuid() != 0:
        parser.error("Administrator access required")
    if Path("/etc/ghostos-install-state").read_text().strip() != "installed" or Path("/run/archiso/bootmnt").exists():
        parser.error("Run on installed GhostOS, not live media")
    signal.signal(signal.SIGTERM, interrupted)
    try:
        deploy(Path("/"), REPO, args.action)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"GRUB {args.action} refused: {exc}\n")
    print("GRUB", args.action, "successful; no EFI, kernel, Plymouth or SDDM changes.")
    print("Original console config: /boot/grub/ghostos-text.cfg")
