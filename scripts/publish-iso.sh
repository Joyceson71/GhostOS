#!/usr/bin/env bash
# Publish a compiled ISO and its build metadata without interactive overwrite.
set -euo pipefail
[[ $# == 3 ]] || { echo "Usage: $0 STAGE OUTPUT ISO" >&2; exit 2; }
root=$(cd "$(dirname "$0")/.." && pwd)
stage=$1
out=$2
iso=$3
[[ "$iso" =~ ^ghostos-[0-9]+\.[0-9]+\.[0-9]+([-][0-9A-Za-z.-]+)?-x86_64\.iso$ ]] || exit 2
for f in "$iso" "$iso.sha256" "$iso.commit" "$iso.build.json"; do
    [[ -s "$stage/$f" && ! -L "$stage/$f" ]] || { echo "Missing staged artifact: $f" >&2; exit 1; }
    [[ ! -L "$out/$f" && ! -d "$out/$f" ]] || { echo "Unsafe output path: $f" >&2; exit 1; }
done
grep -Eq "^[0-9a-f]{40}$" "$stage/$iso.commit"
[[ $(wc -l < "$stage/$iso.commit") == 1 ]]
# Strict single-file manifest; never allow the sidecar to reference another path.
read -r hash name extra < "$stage/$iso.sha256"
[[ "$hash" =~ ^[0-9a-f]{64}$ && "$name" == "$iso" && -z "$extra" ]]
[[ $(wc -l < "$stage/$iso.sha256") == 1 ]]
(cd "$stage" && sha256sum --strict -c "$iso.sha256")
python "$root/scripts/build-provenance.py" verify "$stage/$iso"
# Keep the prior output in the same filesystem until successful post-publish checks.
# Reflinks preserve prior output cheaply on supported filesystems.
if [[ -e "$out/$iso" || -e "$out/$iso.sha256" || -e "$out/$iso.commit" || -e "$out/$iso.build.json" ]]; then
    backup=$(mktemp -d "$out/.previous-XXXXXXXX")
    for f in "$iso" "$iso.sha256" "$iso.commit" "$iso.build.json"; do
        if [[ -e "$out/$f" ]]; then cp --reflink=auto -- "$out/$f" "$backup/$f"; fi
    done
    echo "Prior output preserved at $backup"
fi
# Force replacement even when the destination is owned by root and stdin is a TTY.
# Publish the ISO first. An interrupted metadata update will be detected by checksum.
mv -fT -- "$stage/$iso" "$out/$iso"
(cd "$out" && printf '%s  %s\n' "$hash" "$iso" | sha256sum --strict -c -)
mv -fT -- "$stage/$iso.sha256" "$out/$iso.sha256"
mv -fT -- "$stage/$iso.build.json" "$out/$iso.build.json"
mv -fT -- "$stage/$iso.commit" "$out/$iso.commit"
(cd "$out" && sha256sum --strict -c "$iso.sha256")
python "$root/scripts/build-provenance.py" verify "$out/$iso"
echo "Verified published $iso"
