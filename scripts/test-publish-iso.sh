#!/usr/bin/env bash
# Regression: a read-only existing ISO must not survive under a new manifest.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
iso=ghostos-0.5.2-alpha-x86_64.iso
mkdir "$tmp/stage" "$tmp/out"
printf 'old image\n' > "$tmp/out/$iso"
chmod 0444 "$tmp/out/$iso"
printf 'new image\n' > "$tmp/stage/$iso"
printf '%040d\n' 1 > "$tmp/stage/$iso.commit"
(cd "$tmp/stage" && sha256sum "$iso" > "$iso.sha256")
bash "$root/scripts/publish-iso.sh" "$tmp/stage" "$tmp/out" "$iso" </dev/null
grep -Fxq 'new image' "$tmp/out/$iso"
(cd "$tmp/out" && sha256sum --strict -c "$iso.sha256")
grep -Fxq 'old image' "$tmp/out"/.previous-*/"$iso"
# A bad candidate must leave the verified previous output untouched.
printf 'corrupt image\n' > "$tmp/stage/$iso"
printf '%040d\n' 2 > "$tmp/stage/$iso.commit"
cp "$tmp/out/$iso.sha256" "$tmp/stage/$iso.sha256"
if bash "$root/scripts/publish-iso.sh" "$tmp/stage" "$tmp/out" "$iso" >/dev/null 2>&1; then
    echo 'Corrupt candidate was accepted' >&2
    exit 1
fi
(cd "$tmp/out" && sha256sum --strict -c "$iso.sha256")
echo 'ISO publication regression checks passed.'
