#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
source scripts/release-profile.sh
TAG="v$iso_version"
REPO=Joyceson71/GhostOS
DIST="$ROOT/releases/$iso_version"
OUTPUT="$ROOT/out"
die() { echo "$*" >&2; exit 1; }

prepare() {
    mkdir -p "$ROOT/build"
    exec 9>"$ROOT/build/release.lock"
    flock -n 9 || die "Another build or preparation is running."
    test ! -e "$DIST" || die "Release directory exists. Use upload to resume."
    test "$(cat "$OUTPUT/$ISO.commit")" = "$(git rev-parse HEAD)" || die "Rebuild this checkout."
    (cd "$OUTPUT" && sha256sum --strict --check "$ISO.sha256")
    python "$ROOT/scripts/build-provenance.py" verify "$OUTPUT/$ISO"
    report="$ROOT/testing/release-evidence/$ISO.json"
    python "$ROOT/scripts/release-evidence.py" verify "$OUTPUT/$ISO" "$report"
    mkdir -p "$ROOT/releases"
    stage=$(mktemp -d "$ROOT/releases/.stage-XXXXXXXX")
    trap 'rm -rf -- "$stage"' EXIT
    cd "$stage"
    split -b 1900M -d -a 2 "$OUTPUT/$ISO" "$ISO.part-"
    sha256sum "$ISO".part-* > SHA256PARTS
    cp "$OUTPUT/$ISO.sha256" SHA256SUMS
    python "$ROOT/scripts/verify-split-iso.py" "$stage"
    cp "$ROOT/keys/ghostos-release-v2.asc" ghostos-release-key.asc
    cp "$OUTPUT/$ISO.build.json" BUILD-PROVENANCE.json
    cp BUILD-PROVENANCE.json BUILD-INFO.json
    cp "$ROOT/docs/releases/$iso_version.md" RELEASE-NOTES.md
    cp "$report" RUNTIME-REPORT.json
    sha256sum BUILD-PROVENANCE.json BUILD-INFO.json RELEASE-NOTES.md RUNTIME-REPORT.json > SHA256METADATA
    for manifest in SHA256SUMS SHA256PARTS SHA256METADATA; do
        gpg --armor --local-user "$KEY" --detach-sign "$manifest"
    done
    cat > DOWNLOAD-INSTRUCTIONS.txt <<TEXT
GhostOS $iso_version (x86_64)
Download all numbered parts, three manifests, signatures, build and runtime reports, release notes and public key into an empty folder.
Confirm the primary fingerprint against docs/SIGNING-KEYS.md at the release tag: $KEY
gpg --show-keys --fingerprint ghostos-release-key.asc
gpg --import ghostos-release-key.asc
gpg --verify SHA256SUMS.asc SHA256SUMS
gpg --verify SHA256PARTS.asc SHA256PARTS
gpg --verify SHA256METADATA.asc SHA256METADATA
sha256sum -c SHA256METADATA
Linux: sha256sum -c SHA256PARTS && cat $ISO.part-* > $ISO && sha256sum -c SHA256SUMS
Windows CMD: copy /b $(printf '%s\n' "$ISO".part-* | paste -sd+) $ISO
Windows PowerShell: (Get-FileHash $ISO -Algorithm SHA256).Hash
Compare the Windows hash to SHA256SUMS. Test in a VM before installation.
TEXT
    cp "$OUTPUT/$ISO.commit" .commit
    cd "$ROOT"
    mv -T "$stage" "$DIST"
    flock -u 9
}

upload() {
    cd "$DIST"
    commit=$(git rev-parse HEAD)
    test "$(cat .commit)" = "$commit" || die "Prepared source commit mismatch."
    test "$(gh api "repos/$REPO/commits/$TAG" --jq .sha)" = "$commit" || die "Remote tag must point to $commit."
    cmp ghostos-release-key.asc "$ROOT/keys/ghostos-release-v2.asc"
    keyring=$(mktemp -d)
    trap 'rm -rf -- "$keyring"' EXIT
    gpg --batch --dearmor --output "$keyring/public.gpg" ghostos-release-key.asc
    for manifest in SHA256SUMS SHA256PARTS SHA256METADATA; do
        gpgv --keyring "$keyring/public.gpg" --status-fd 1 "$manifest.asc" "$manifest" |
            awk -v key="$KEY" '$2=="VALIDSIG" && ($3==key || $NF==key) {ok=1} END {exit !ok}'
    done
    sha256sum BUILD-PROVENANCE.json BUILD-INFO.json RELEASE-NOTES.md RUNTIME-REPORT.json | cmp - SHA256METADATA
    hash=$(cut -d' ' -f1 SHA256SUMS)
    jq -e --arg sha "$hash" --arg commit "$commit" '.sha256==$sha and .inputs.commit==$commit' BUILD-PROVENANCE.json >/dev/null
    jq -e --arg sha "$hash" --arg commit "$commit" '.sha256==$sha and .commit==$commit' RUNTIME-REPORT.json >/dev/null
    sha256sum "$ISO".part-* | cmp - SHA256PARTS
    python "$ROOT/scripts/verify-split-iso.py" "$DIST"
    # Recheck gate completeness on the authenticated staged report, not just its identity.
    python - "$ROOT/scripts/release-evidence.py" "$ISO" "$hash" "$commit" <<'PYREPORT'
import json,runpy,sys
validator=runpy.run_path(sys.argv[1])
validator["validate_report"](json.load(open("RUNTIME-REPORT.json")),
    {"schema":1,"iso":sys.argv[2],"sha256":sys.argv[3],"commit":sys.argv[4]})
PYREPORT
    if ! gh release view "$TAG" -R "$REPO" >/dev/null; then
        flags=(--draft --verify-tag --latest=false)
        if [[ "$iso_version" == *-* ]]; then flags+=(--prerelease); fi
        gh release create "$TAG" -R "$REPO" "${flags[@]}" --title "GhostOS $iso_version" --notes-file DOWNLOAD-INSTRUCTIONS.txt
    fi
    remote=$(gh release view "$TAG" -R "$REPO" --json isDraft,apiUrl)
    [[ $(jq -r .isDraft <<< "$remote") == true ]] || die "This release is already public."
    endpoint="$(jq -r .apiUrl <<< "$remote")/assets"
    inventory() { gh api --paginate "$endpoint" | jq -s 'add'; }
    assets=("$ISO".part-* SHA256SUMS SHA256SUMS.asc SHA256PARTS SHA256PARTS.asc SHA256METADATA SHA256METADATA.asc BUILD-PROVENANCE.json BUILD-INFO.json RELEASE-NOTES.md RUNTIME-REPORT.json ghostos-release-key.asc DOWNLOAD-INSTRUCTIONS.txt)
    snapshot=$(inventory)
    for file in "${assets[@]}"; do
        if ! jq -e --arg f "$file" 'any(.[]; .name == $f)' <<< "$snapshot" >/dev/null; then
            gh release upload "$TAG" "$file" -R "$REPO"
        fi
    done
    snapshot=$(inventory)
    test "$(jq length <<< "$snapshot")" = "${#assets[@]}" || die "Unexpected remote asset count."
    for file in "${assets[@]}"; do
        hash=$(sha256sum "$file" | cut -d' ' -f1)
        jq -e --arg f "$file" --arg d "sha256:$hash" --argjson s "$(stat -c %s "$file")" \
            'any(.[]; .name==$f and .state=="uploaded" and .size==$s and .digest==$d)' <<< "$snapshot" >/dev/null ||
            die "Remote asset failed verification: $file"
    done
    echo "Verified all ${#assets[@]} assets on draft $TAG."
}

test -z "$(git status --porcelain)" || die "Commit source changes before releasing."
case "${1:-all}" in
    prepare) prepare ;;
    upload) upload ;;
    all) if [[ ! -d "$DIST" ]]; then prepare; fi; upload ;;
    *) die "Usage: $0 [prepare|upload]" ;;
esac
