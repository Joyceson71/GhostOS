#!/usr/bin/env bash
# Explicit, user-local setup; no privileged operations or background services.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
kit="${XDG_DATA_HOME:-$HOME/.local/share}/ghostos/webdev"
bin="$HOME/.local/bin"
export PATH="$bin:$PATH"
mkdir -p "$kit" "$bin"
command -v node >/dev/null && command -v npm >/dev/null
node -e 'if (Number(process.versions.node.split(".")[0]) < 22) process.exit(1)'
if [[ ! -e "$kit/package.json" ]]; then
    printf '{"name":"ghostos-webdev-toolkit","version":"1.0.0","private":true}\n' >"$kit/package.json"
fi
mapfile -t packages < <(python -c 'import json,sys; print("\n".join(json.load(open(sys.argv[1]))["packages"]))' "$root/dev/web/tools.json")
mapfile -t commands < <(python -c 'import json,sys; print("\n".join(json.load(open(sys.argv[1]))["commands"]))' "$root/dev/web/tools.json")
if [[ -f "$root/dev/web/package-lock.json" && -f "$root/dev/web/package.json" && ! -d "$kit/node_modules" ]]; then
    cp "$root/dev/web/package.json" "$root/dev/web/package-lock.json" "$kit/"
    npm --prefix "$kit" ci --no-fund
else
    npm --prefix "$kit" install --save-exact --no-fund "${packages[@]}"
fi
for name in "${commands[@]}"; do
    test -x "$kit/node_modules/.bin/$name"
    if [[ ! -e "$bin/$name" && ! -L "$bin/$name" ]]; then ln -s "$kit/node_modules/.bin/$name" "$bin/$name"; fi
    printf '%s: ' "$name"
    timeout 20 "$bin/$name" --version
done
if [[ "${1:-}" == --extensions ]]; then
    mapfile -t extensions < <(python -c 'import json,sys; print("\n".join(json.load(open(sys.argv[1]))["extensions"]))' "$root/dev/web/tools.json")
    for id in "${extensions[@]}"; do code --install-extension "$id"; done
fi
