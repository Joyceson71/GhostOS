#!/usr/bin/env python3
"""Synchronize declared GhostOS-owned paths, or check them without writing.

Only these specific repository paths are managed. The rest of the Archiso
overlay is intentionally not deleted or overwritten.
"""
import argparse
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "iso/ghostos"
OVERLAY = PROFILE / "airootfs"
TREES = (
    ("lib/ghostos/luna_core", OVERLAY / "usr/local/lib/ghostos/luna_core"),
    ("config", OVERLAY / "etc/skel/.config"),
    ("installer/calamares", OVERLAY / "etc/calamares"),
    ("branding/grub/obsidian", PROFILE / "grub/themes/obsidian"),
    ("branding/grub/obsidian", OVERLAY / "usr/share/grub/themes/obsidian"),
    ("branding/sddm/ghostos", OVERLAY / "usr/share/sddm/themes/ghostos"),
    ("branding/plymouth/ghostos", OVERLAY / "usr/share/plymouth/themes/ghostos"),
    ("branding/wallpapers", OVERLAY / "usr/share/backgrounds/ghostos"),
    ("branding/themes", OVERLAY / "usr/share/ghostos/themes"),
    ("branding/cursors/GhostOS", OVERLAY / "usr/share/icons/GhostOS"),
    ("branding/cursors/GhostOS-Phantom", OVERLAY / "usr/share/icons/GhostOS-Phantom"),
    ("branding/cursors/GhostOS-Apparition", OVERLAY / "usr/share/icons/GhostOS-Apparition"),
)
TOOLS = (
    "luna", "luna-browser-host", "luna-theme", "luna-wallpaper",
    "ghost-backup", "ghost-doctor", "ghost-health", "ghost-install",
    "ghost-maintenance", "ghostos-diagnostics", "ghost-power", "ghost-recovery",
    "ghost-report", "ghost-session-guard", "ghost-shell", "ghost-theme", "ghost-sidebar", "ghost-update",
    "ghost-vm-agent", "ghost-vm-check", "ghost-control", "ghost-wallpaper", "ghost-fetch", "ghost-render-wallpaper", "ghost-palette", "ghost-wallpaper-cache", "ghost-hardware", "ghost-eye", "ghost-shield", "ghost-command", "ghost-vault", "ghost-profiles", "ghost-trace", "ghost-void", "ghost-restore", "ghost-performance", "luna-rhythm",
)
FILES = [(ROOT / "tools" / name, OVERLAY / "usr/local/bin" / name, True)
         for name in TOOLS] + [
    (ROOT / "branding/identity/logo.svg", OVERLAY / "usr/share/pixmaps/ghostos.svg", False),
    (ROOT / "config/fastfetch/ghostos.txt", OVERLAY / "usr/share/ghostos/branding/logo.txt", False),
    (ROOT / "security/ghostos-firewall.nft", OVERLAY / "etc/ghostos/firewall.nft", False),
    (ROOT / "installer/systemd/ghostos-firewall.service", OVERLAY / "usr/lib/systemd/system/ghostos-firewall.service", False),
    (ROOT / "security/60-ghostos-hardening.conf", OVERLAY / "etc/sysctl.d/60-ghostos-hardening.conf", False),
    (ROOT / "security/70-ghostos-resolver.conf", OVERLAY / "etc/systemd/resolved.conf.d/70-ghostos-resolver.conf", False),
    (ROOT / "boot/initramfs/ghostkernel-ext4-recovery.conf", OVERLAY / "usr/share/ghostos/boot/ghostkernel-ext4-recovery.conf", False),
    (ROOT / "tools/ghost-install-finalize", OVERLAY / "usr/local/lib/ghostos/install-finalize", True),
    (ROOT / "tools/ghost-normalize-locale", OVERLAY / "usr/local/lib/ghostos/normalize-locale", True),
    (ROOT / "installer/desktop/ghostos-installer.desktop", OVERLAY / "usr/share/applications/ghostos-installer.desktop", False),
    (ROOT / "installer/desktop/ghostos-control.desktop", OVERLAY / "usr/share/applications/ghostos-control.desktop", False),
    (ROOT / "installer/desktop/ghostos-notifications.desktop", OVERLAY / "usr/share/applications/ghostos-notifications.desktop", False),
    (ROOT / "installer/desktop/ghostos-network.desktop", OVERLAY / "usr/share/applications/ghostos-network.desktop", False),
    (ROOT / "installer/desktop/ghostos-battery.desktop", OVERLAY / "usr/share/applications/ghostos-battery.desktop", False),
    (ROOT / "installer/desktop/ghostos-update.desktop", OVERLAY / "usr/share/applications/ghostos-update.desktop", False),
    (ROOT / "installer/systemd/user/ghostos-luna.service", OVERLAY / "usr/lib/systemd/user/ghostos-luna.service", False),
    (ROOT / "installer/systemd/user/ghostos-luna-wake.service", OVERLAY / "usr/lib/systemd/user/ghostos-luna-wake.service", False),
    (ROOT / "installer/systemd/user/ghostos-luna-ui.service", OVERLAY / "usr/lib/systemd/user/ghostos-luna-ui.service", False),
    (ROOT / "installer/systemd/user/luna-lunar-cycle.service", OVERLAY / "usr/lib/systemd/user/luna-lunar-cycle.service", False),
    (ROOT / "installer/systemd/user/luna-lunar-cycle.timer", OVERLAY / "usr/lib/systemd/user/luna-lunar-cycle.timer", False),
    (ROOT / "installer/desktop/ghostos-luna.desktop", OVERLAY / "usr/share/applications/ghostos-luna.desktop", False),
    (ROOT / "installer/desktop/ghostos-lab.desktop", OVERLAY / "usr/share/applications/ghostos-lab.desktop", False),
    (ROOT / "installer/desktop/ghostos-eye.desktop", OVERLAY / "usr/share/applications/ghostos-eye.desktop", False),
    (ROOT / "installer/desktop/ghostos-shield.desktop", OVERLAY / "usr/share/applications/ghostos-shield.desktop", False),
    (ROOT / "installer/desktop/ghostos-command.desktop", OVERLAY / "usr/share/applications/ghostos-command.desktop", False),
    (ROOT / "installer/desktop/ghostos-vault.desktop", OVERLAY / "usr/share/applications/ghostos-vault.desktop", False),
    (ROOT / "installer/desktop/ghostos-profiles.desktop", OVERLAY / "usr/share/applications/ghostos-profiles.desktop", False),
    (ROOT / "installer/desktop/ghostos-trace.desktop", OVERLAY / "usr/share/applications/ghostos-trace.desktop", False),
    (ROOT / "installer/desktop/ghostos-restore.desktop", OVERLAY / "usr/share/applications/ghostos-restore.desktop", False),
    (ROOT / "tools/ghostctl", ROOT / "pkgbuilds/ghostctl/ghostctl", True),
    (ROOT / "tools/ghost-fs", ROOT / "pkgbuilds/ghostctl/ghost-fs", True),
    (ROOT / "tools/ghost-security", ROOT / "pkgbuilds/ghostctl/ghost-security", True),
    (ROOT / "tools/ghost-boot", ROOT / "pkgbuilds/ghostctl/ghost-boot", True),
    (ROOT / "tools/ghost", ROOT / "pkgbuilds/ghostctl/ghost", True),
]

def safe_path(path):
    """Never follow symlinks when updating a managed path."""
    for item in (path, *path.parents):
        if item == ROOT:
            return
        if item.is_symlink():
            raise ValueError(f"Symlink in managed path: {item}")
    raise ValueError(f"Outside checkout: {path}")

def inventory(directory):
    safe_path(directory)
    if not directory.exists():
        return {}
    if not directory.is_dir():
        raise ValueError(f"Expected directory: {directory}")
    result = {}
    for path in directory.rglob("*"):
        safe_path(path)
        if path.is_file():
            result[path.relative_to(directory)] = path
        elif not path.is_dir():
            raise ValueError(f"Unsupported file type: {path}")
    return result

def sync_file(src, dst, executable, apply, changes):
    safe_path(src)
    safe_path(dst)
    if not src.is_file():
        raise ValueError(f"Missing source: {src}")
    if (dst.is_file() and src.read_bytes() == dst.read_bytes()
            and bool(dst.stat().st_mode & 0o111) == executable):
        return
    changes.append(f"update {dst.relative_to(ROOT)}")
    if apply:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        dst.chmod(0o755 if executable else 0o644)

def synchronize(apply=False):
    changes = []
    for source, dest in TREES:
        src = ROOT / source
        expected = inventory(src)
        if not expected:
            raise ValueError(f"Empty managed source tree: {src}")
        actual = inventory(dest)
        for rel in sorted(expected):
            f = expected[rel]
            sync_file(f, dest / rel, bool(f.stat().st_mode & 0o111), apply, changes)
        for rel in sorted(actual.keys() - expected.keys()):
            changes.append(f"remove stale {actual[rel].relative_to(ROOT)}")
            if apply:
                actual[rel].unlink()
    for src, dst, executable in FILES:
        sync_file(src, dst, executable, apply, changes)
    for item in changes:
        print(item)
    return changes

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="write only the declared managed paths")
    args = parser.parse_args()
    try:
        changes = synchronize(args.apply)
    except (OSError, ValueError) as err:
        print(err, file=sys.stderr)
        return 1
    if changes and not args.apply:
        print("Managed profile drift; run python scripts/sync-profile.py --apply and review git diff.", file=sys.stderr)
        return 1
    print("Managed profile synchronized." if args.apply else "Managed profile is current.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
