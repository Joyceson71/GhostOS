#!/usr/bin/env bash
# Explicit, user-local setup; no privileged operations or background services.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
kit="${XDG_DATA_HOME:-$HOME/.local/share}/ghostos/webdev"
bin="$HOME/.local/bin"
export PATH="$bin:$PATH"
case "${1:-}" in ""|--extensions|--check) ;; *) echo "Usage: $0 [--extensions|--check]" >&2; exit 2;; esac
[[ $# -le 1 ]] || exit 2
if [[ "${1:-}" == --check ]]; then exec python "$root/scripts/check-webdev.py" --installed; fi
python "$root/scripts/check-webdev.py"
mkdir -p "$kit" "$bin"
command -v node >/dev/null && command -v npm >/dev/null
node -e 'if (Number(process.versions.node.split(".")[0]) < 22) process.exit(1)'
if [[ -e "$kit/package.json" || -e "$kit/package-lock.json" ]]; then
    # Preserve local changes and avoid silently upgrading a working toolkit.
    python - "$root/dev/web" "$kit" <<'PYLOCK'
import json,sys
from pathlib import Path
a,b=map(Path,sys.argv[1:])
for name in ("package.json","package-lock.json"):
    if json.loads((a/name).read_text())!=json.loads((b/name).read_text()):
        raise SystemExit("Existing toolkit differs from pinned release: "+name)
PYLOCK
else
    cp "$root/dev/web/package.json" "$root/dev/web/package-lock.json" "$kit/"
fi
if [[ ! -d "$kit/node_modules" ]]; then
    echo "Checking public pinned dependency metadata against registry.npmjs.org."
    echo "High/critical findings or unavailable advisory results block a new toolkit install."
    python "$root/scripts/audit-webdev.py" --online
    npm --prefix "$kit" ci --no-fund
fi
mapfile -t commands < <(python -c 'import json,sys; print("\n".join(json.load(open(sys.argv[1]))["commands"]))' "$root/dev/web/tools.json")
for name in "${commands[@]}"; do
    test -x "$kit/node_modules/.bin/$name"
    if [[ ! -e "$bin/$name" && ! -L "$bin/$name" ]]; then ln -s "$kit/node_modules/.bin/$name" "$bin/$name"; fi
done
python "$root/scripts/check-webdev.py" --installed
if [[ "${1:-}" == --extensions ]]; then
    mapfile -t extensions < <(python -c 'import json,sys; print("\n".join(json.load(open(sys.argv[1]))["extensions"]))' "$root/dev/web/tools.json")
    for id in "${extensions[@]}"; do code --install-extension "$id"; done
fi
