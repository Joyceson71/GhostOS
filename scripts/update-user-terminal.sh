#!/usr/bin/env bash
# Install the terminal experience for the current desktop user, without root.
set -euo pipefail
umask 077
(( EUID != 0 )) || { echo "Run as your desktop user, not root." >&2; exit 1; }
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
config="${XDG_CONFIG_HOME:-$HOME/.config}"
mkdir -p "$config"/{kitty,fastfetch,ghostos} "$HOME/.local/bin"
python3 - "$root" "$config" "$HOME" <<'PY'
from pathlib import Path
from datetime import datetime
import os, re, shutil, sys, tempfile
root, config, home = map(Path, sys.argv[1:])
backup = home / ".local/share/ghostos/terminal-backups" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
backup.mkdir(parents=True, mode=0o700)
updates = {
    config / "fastfetch/config.jsonc": (root / "config/fastfetch/config.jsonc").read_text(),
    config / "ghostos/terminal.bash": (root / "config/ghostos/terminal.bash").read_text(),
    home / ".local/bin/ghost-fetch": (root / "tools/ghost-fetch").read_text(),
    home / ".local/bin/ghost-wallpaper-cache": (root / "tools/ghost-wallpaper-cache").read_text(),
}
kitty = config / "kitty/kitty.conf"
text = kitty.read_text() if kitty.exists() else (root / "config/kitty/kitty.conf").read_text()
for name, value in {"background_opacity":"1.0", "window_padding_width":"14", "cursor_blink_interval":"0",
                    "scrollback_lines":"3000", "tab_bar_style":"powerline", "tab_bar_edge":"bottom"}.items():
    pattern = re.compile(r"^\s*" + re.escape(name) + r"\s+[^\n]*$", re.M)
    text = pattern.sub("", text).rstrip() + "\n" + name + " " + value + "\n"
updates[kitty] = text
rc = home / ".bashrc"
text = rc.read_text() if rc.exists() else ""
start = "# BEGIN GHOSTOS TERMINAL"
end = "# END GHOSTOS TERMINAL"
if start in text:
    before, _, tail = text.partition(start)
    _, marker, after = tail.partition(end)
    if not marker: raise SystemExit("Incomplete GhostOS Bash configuration block")
    text = before + after
updates[rc] = text.rstrip() + "\n\n" + start + '\nif [[ -r "${XDG_CONFIG_HOME:-$HOME/.config}/ghostos/terminal.bash" ]]; then\n    source "${XDG_CONFIG_HOME:-$HOME/.config}/ghostos/terminal.bash"\nfi\n' + end + "\n"
for p in updates:
    if p.is_symlink() or (p.exists() and not p.is_file()):
        raise SystemExit(f"Refusing to replace non-regular configuration: {p}")
for i, (p, text) in enumerate(updates.items()):
    if p.exists():
        shutil.copy2(p, backup / f"{i}-{p.name}")
    with tempfile.NamedTemporaryFile(mode="w", dir=p.parent, delete=False) as f:
        f.write(text)
        tmp = Path(f.name)
    tmp.chmod(0o755 if p.name in ("ghost-fetch", "ghost-wallpaper-cache") else (p.stat().st_mode & 0o777 if p.exists() else 0o644))
    tmp.replace(p)
(backup / "paths.txt").write_text("\n".join(f"{i}: {p}" for i,p in enumerate(updates)) + "\n")
print("Terminal configuration installed. Backup:", backup)
PY
