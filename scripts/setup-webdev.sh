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
mkdir -p "$(dirname "$kit")" "$bin"
command -v node >/dev/null && command -v npm >/dev/null
/usr/bin/node -e 'if (Number(process.versions.node.split(".")[0]) < 22) process.exit(1)'
if [[ -e "$kit" || -L "$kit" ]]; then
    # Preserve the current installation rather than silently changing tools.
    test -d "$kit" && test ! -L "$kit"
    python - "$root/dev/web" "$kit" <<'PYLOCK'
import json,sys
from pathlib import Path
a,b=map(Path,sys.argv[1:])
for name in ("package.json","package-lock.json"):
    if json.loads((a/name).read_text())!=json.loads((b/name).read_text()):
        raise SystemExit("Existing toolkit differs from pinned release: "+name)
PYLOCK
    test -d "$kit/node_modules" || { echo "Incomplete existing toolkit; review before moving it aside." >&2; exit 1; }
else
    echo "Checking public pinned dependency metadata against registry.npmjs.org."
    python "$root/scripts/audit-webdev.py" --online
    stage=$(mktemp -d "$(dirname "$kit")/.webdev-stage-XXXXXXXX")
    trap 'rm -rf -- "$stage"' EXIT
    cp "$root/dev/web/package.json" "$root/dev/web/package-lock.json" "$stage/"
    mkdir -m700 "$stage/.npm-home" "$stage/.npm-cache"
    touch "$stage/.npm-user" "$stage/.npm-global"
    env -i PATH=/usr/bin:/bin HOME="$stage/.npm-home" LANG=C.UTF-8 \
        NPM_CONFIG_USERCONFIG="$stage/.npm-user" NPM_CONFIG_GLOBALCONFIG="$stage/.npm-global" \
        NPM_CONFIG_CACHE="$stage/.npm-cache" NPM_CONFIG_REGISTRY=https://registry.npmjs.org/ \
        NPM_CONFIG_FETCH_RETRIES=0 NPM_CONFIG_FETCH_TIMEOUT=30000 \
        /usr/bin/npm --prefix "$stage" ci --ignore-scripts --no-audit --no-fund
    rm -rf -- "$stage/.npm-home" "$stage/.npm-cache" "$stage/.npm-user" "$stage/.npm-global"
    python "$root/scripts/init-webdev-runtime.py" "$stage"
    # Do not publish the directory until its pinned commands exist.
    python - "$root" "$stage" <<'PYVERIFY'
import json,os,sys
from pathlib import Path
root,stage=map(Path,sys.argv[1:])
for name in json.loads((root/"dev/web/tools.json").read_text())["commands"]:
    command=stage/"node_modules/.bin"/name
    if not command.is_file() or not os.access(command,os.X_OK):
        raise SystemExit("Missing staged command: "+name)
PYVERIFY
    mv -T --no-clobber -- "$stage" "$kit"
    test ! -e "$stage" || { echo "Toolkit destination appeared; refusing overwrite." >&2; exit 1; }
    trap - EXIT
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
