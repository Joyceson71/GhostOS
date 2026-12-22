"""Single source of truth for the desktop update package inventory."""
from pathlib import Path
import shutil
import sys

TOOLS = (
    "luna", "luna-browser-host", "luna-theme", "luna-wallpaper",
    "ghost-backup", "ghost-control", "ghost-doctor", "ghost-fetch", "ghost-health",
    "ghost-maintenance", "ghost-palette", "ghost-power", "ghost-recovery",
    "ghost-render-wallpaper", "ghost-report", "ghost-session-guard", "ghost-shell", "ghost-sidebar", "ghost-theme",
    "ghost-update", "ghost-vm-check", "ghost-wallpaper", "ghost-wallpaper-cache",
    "ghost-desktop-status", "ghost-desktop-migrate", "ghost-hardware",
    "ghost-eye", "ghost-shield", "ghost-command", "ghost-vault", "ghost-profiles",
    "ghost-trace", "ghost-void", "ghost-restore", "ghost-performance", "luna-rhythm",
)
DEFAULTS = Path("usr/share/ghostos/desktop-defaults")

def inventory(root):
    files = {Path("usr/bin") / name: (root / "tools" / name, 0o755)
             for name in TOOLS}
    files[Path("usr/share/applications/ghostos-profiles.desktop")] = (root/"installer/desktop/ghostos-profiles.desktop",0o644)
    files[Path("usr/share/applications/ghostos-control.desktop")] = (root/"installer/desktop/ghostos-control.desktop",0o644)
    for unit in ("ghostos-luna.service","ghostos-luna-wake.service","ghostos-luna-ui.service","luna-lunar-cycle.service","luna-lunar-cycle.timer"):
        files[Path("usr/lib/systemd/user")/unit]=(root/"installer/systemd/user"/unit,0o644)
    for path in sorted((root / "lib/ghostos/luna_core").glob("*.py")):
        files[Path("usr/lib/ghostos/luna_core") / path.name]=(path,0o644)
    for theme in ("GhostOS-Apparition",):
        for path in sorted((root/"branding/cursors"/theme).rglob("*")):
            if path.is_file():
                files[Path("usr/share/icons")/theme/path.relative_to(root/"branding/cursors"/theme)]=(path,0o644)
    for path in sorted((root / "config").rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Unexpected configuration symlink: {path}")
        if path.is_file():
            files[DEFAULTS / "config" / path.relative_to(root / "config")] = (path, 0o644)
    for path in sorted((root / "branding/wallpapers/concepts").glob("*.png")):
        files[DEFAULTS / "branding/wallpapers/concepts" / path.name] = (path, 0o644)
    for name in ("ghostos.txt",):
        assert (root / "config/fastfetch" / name).is_file()
    for dest, (source, mode) in files.items():
        if source.is_symlink() or not source.is_file():
            raise ValueError(f"Invalid source: {source}")
    return files

def stage(root, target):
    if target.exists():
        raise ValueError("Payload must be created in a fresh staging directory")
    target.mkdir(parents=True)
    for relative, (source, mode) in inventory(root).items():
        dest = target / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
        dest.chmod(mode)

if __name__ == "__main__":
    stage(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
