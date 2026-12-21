#!/usr/bin/env bash
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

AIROOT="$ROOT/iso/ghostos/airootfs"
PROFILE="$ROOT/iso/ghostos"
REPO="$ROOT/repo/x86_64"

MODE="${1:---full}"
case "$MODE" in --source-only|--full) ;; *) echo "Usage: $0 [--source-only|--full]" >&2; exit 2 ;; esac
PASS=0
FAIL=0

check() {
    local name="$1"
    shift

    if "$@"; then
        echo "[PASS] $name"
        ((PASS+=1))
    else
        echo "[FAIL] $name"
        ((FAIL+=1))
    fi
}

echo "=================================="
echo " GhostOS Release Validation"
echo "=================================="

check "Managed profile consistency" python scripts/sync-profile.py
check "Build inputs" python scripts/check-build-inputs.py
check "Distribution inventory fixtures" python -B scripts/check-ghostos-distribution-audit.py
check "Repository channel preview fixtures" python -B scripts/check-ghostos-channel-preview.py
check "GhostPkg planning fixtures" python -B scripts/check-ghostpkg.py

# 1. SYSTEM IDENTITY

check "GhostOS identity" \
    grep -Fxq 'ID=ghostos' "$AIROOT/etc/os-release"

check "Release metadata" \
    test -s "$AIROOT/etc/ghostos-release"

check "No os-release package conflict" \
    test ! -e "$AIROOT/usr/lib/os-release"

# 2. DESKTOP COMPONENTS

for tool in \
    luna \
    ghost-shell \
    ghost-sidebar \
    ghost-theme \
    ghost-health \
    ghost-control \
    ghost-hardware \
    ghost-eye \
    ghost-shield \
    ghost-command \
    ghost-vault \
    ghost-profiles \
    ghost-trace \
    ghost-void \
    ghost-restore \
    ghost-performance \
    ghost-wallpaper \
    ghost-fetch \
    ghost-render-wallpaper \
    ghost-palette \
    ghost-wallpaper-cache \
    ghost-install \
    ghost-update \
    ghost-backup \
    ghost-recovery \
    ghost-doctor \
    ghost-maintenance \
    ghost-session-guard \
    ghost-report \
    ghost-vm-agent \
    ghost-vm-check; do

    check "Utility: $tool" \
        test -x "$AIROOT/usr/local/bin/$tool"

done

# 3. SHELL SCRIPT VALIDATION

while IFS= read -r -d '' file; do
    check "Bash: $file" bash -n "$file"
done < <(find scripts -name '*.sh' -print0)

for file in tools/ghost-*; do
    if [[ -f "$file" ]]; then
        if head -n 1 "$file" | grep -Eq '^#!.*python3([[:space:]]|$)'; then
            check "Utility syntax: $file" python -c 'import ast, pathlib, sys; ast.parse(pathlib.Path(sys.argv[1]).read_text())' "$file"
        else
            check "Utility syntax: $file" bash -n "$file"
        fi
    fi
done

# 4. HYPRLAND CONFIGURATION

while IFS= read -r -d '' file; do
    check "Lua: $file" luac -p "$file"
done < <(find config/hypr -name '*.lua' -print0)

if grep -q 'curve = ' config/hypr/modules/motion.lua; then
    echo "[FAIL] Obsolete animation parameter"
    ((FAIL+=1))
else
    echo "[PASS] GhostMotion parameter correction"
    ((PASS+=1))
fi

# 5. THEME ENGINE

check "Theme JSON" \
    python -m json.tool config/ghostos/themes.json

check "Exactly six theme definitions" \
    jq -e 'keys == ["eternal-light","faithful-witness","lesser-light","luna-drift","moonlit-refuge","night-of-praise"]' config/ghostos/themes.json

check "Theme profiles match palette definitions" \
    jq -e -s '(.[0] | keys) == (.[1] | keys)' config/ghostos/themes.json config/ghostos/desktop-profiles.json

for n in luna-drift faithful-witness lesser-light moonlit-refuge night-of-praise eternal-light; do
    check "Concept wallpaper: $n" \
        test -s "$AIROOT/usr/share/backgrounds/ghostos/concepts/$n.png"
    check "Concept wallpaper mirror: $n" \
        cmp "branding/wallpapers/concepts/$n.png" "$AIROOT/usr/share/backgrounds/ghostos/concepts/$n.png"
done

check "Exactly six installed wallpaper PNGs" \
    bash -c 'test "$(find "$1" -type f -iname "*.png" | wc -l)" -eq 6' _ "$AIROOT/usr/share/backgrounds/ghostos"

# 6. VIRTUALBOX PACKAGE CONFLICT

if grep -Fxq 'virtualbox-guest-utils-nox' \
    "$PROFILE/packages.x86_64" &&
   grep -Fxq 'virtualbox-guest-utils' \
    "$PROFILE/packages.x86_64"; then

    echo "[FAIL] Conflicting VirtualBox packages"
    ((FAIL+=1))
else
    echo "[PASS] No VirtualBox package conflict"
    ((PASS+=1))
fi

# 7. GRUB

check "GRUB configuration" \
    grub-script-check "$PROFILE/grub/grub.cfg"

check "GRUB isolated deployment and rollback" python scripts/check-grub-deploy.py
check "GRUB preview integrity and native decoder guard" python scripts/check-grub-preview.py

check "GhostGRUB theme" \
    test -s "$PROFILE/grub/themes/obsidian/theme.txt"

check "Installed GRUB theme" \
    test -s "$AIROOT/usr/share/grub/themes/obsidian/theme.txt"

# 8. INSTALLER

check "Installer settings" \
    test -s "$AIROOT/etc/calamares/settings.conf"

check "Installer finalizer" \
    test -x "$AIROOT/usr/local/lib/ghostos/install-finalize"

check "Finalizer syntax" \
    bash -n tools/ghost-install-finalize

check "Installer module sequence" python - <<'PY'
from pathlib import Path
import yaml

settings = yaml.safe_load(
    Path("installer/calamares/settings.conf").read_text()
)

jobs = []

for stage in settings["sequence"]:
    jobs.extend(stage.get("exec", []))

required = [
    "partition",
    "mount",
    "unpackfs",
    "fstab",
    "users",
    "bootloader",
    "umount"
]

missing = [job for job in required if job not in jobs]

if missing:
    print("Missing installation jobs:", missing)
    raise SystemExit(1)

print("Required installation jobs present")
PY

check "Live-boot regression checks" python scripts/check-live-regressions.py
check "Installed locale compatibility" python scripts/check-locale.py
check "Theme configuration regressions" python scripts/check-themes.py
check "Cinematic live wallpaper assets" python scripts/check-live-wallpapers.py
check "Theme staging and rollback" python -B scripts/check-theme-transaction.py
check "Shell supervisor lifecycle" python -B scripts/check-shell-lifecycle.py
check "Native panel telemetry and monitor state" python -B scripts/check-native-state.py
check "Native desktop service fixtures" python -B scripts/check-native-services.py
check "Native event and capture cache fixtures" python -B scripts/check-native-events.py
check "Shared dialog layout and safe power actions" python scripts/check-dialog-ui.py
check "GhostPresence shell and telemetry" python scripts/check-presence.py
check "Shared desktop action fixtures" python scripts/check-desktop-actions.py
check "GhostEye network monitoring fixtures" python scripts/check-ghost-eye.py
check "Security regression suite" python scripts/check-security-suite.py
check "Luna service resource policy" python scripts/check-luna-resource-policy.py
check "Luna service resource profiler" python scripts/check-luna-service-profile.py
check "Luna workload profiling" python scripts/check-luna-workload-profile.py
check "GhostOS VS Code theme fixtures" python scripts/check-vscode-themes.py
check "GhostCommand search and launch fixtures" python scripts/check-ghost-palette-search.py
check "GhostProfiles profile and launch fixtures" python scripts/check-ghost-profiles.py
check "GhostTrace timeline and navigation fixtures" python scripts/check-ghost-trace.py
check "GhostVoid focus and restoration fixtures" python scripts/check-ghost-void.py
check "Performance report and shared motion policy" python scripts/check-ghost-performance.py

check "ISO publication regression" bash scripts/test-publish-iso.sh
check "Split ISO reconstruction fixtures" python -B scripts/check-release-assets.py
check "Guest control regression" python scripts/check-vm-control.py
check "Hardware and desktop integration" python scripts/check-hardware-desktop.py
check "Obsidian migration rollback fixtures" python scripts/check-obsidian-migration.py
check "GhostControl motion fixtures" python scripts/check-ghost-control.py
check "Original wallpaper integrity" sha256sum --check scripts/original-wallpapers.sha256
check "GhostWallpaper selection fixtures" python scripts/check-ghost-wallpaper.py
check "GhostFetch terminal fixtures" python scripts/check-ghost-fetch.py
check "Wallpaper palette and renderer fixtures" python scripts/check-ghost-palette.py
check "Desktop update package staging" python scripts/check-desktop-package.py
check "Desktop migration and rollback fixtures" python scripts/check-desktop-migration.py
check "Hardware and adaptive performance fixtures" python scripts/check-ghost-hardware.py
check "Ghostctl core diagnostics fixtures" python scripts/check-ghostctl.py
check "GhostKernel configuration fixtures" python scripts/check-ghostkernel.py
check "GhostKernel build status fixtures" python -B scripts/check-ghostkernel-build-status.py
check "GhostKernel deployment readiness fixtures" python -B scripts/check-ghostkernel-deployment-readiness.py
check "GhostKernel dual-kernel transition fixtures" python scripts/check-ghostkernel-transition.py
check "GhostKernel benchmark fixtures" python scripts/check-ghostkernel-benchmark.py
check "GhostKernel workload benchmark fixtures" python scripts/check-ghostkernel-workload.py
check "GhostKernel P-State comparison fixtures" python scripts/check-ghostkernel-pstate.py
check "GhostKernel storage benchmark fixtures" python scripts/check-ghostkernel-storage.py
check "GhostKernel experimental source patch integrity" python scripts/check-ghostkernel-patch-lab.py
check "GhostInitramfs profile fixtures" python scripts/check-ghost-initramfs.py
check "GhostFS recovery inventory fixtures" python scripts/check-ghost-fs.py
check "GhostBoot recovery audit fixtures" python scripts/check-ghost-boot.py
check "Visitor GRUB assets and layout" python scripts/check-grub-theme.py
check "Ghost emblem and cursor assets" python scripts/check-ghost-brand.py
check "Brand installation rollback fixtures" python scripts/check-brand-install.py
check "Fastboot timeout and rollback fixtures" python scripts/check-fastboot.py

# 9. SIGNING KEY VALIDATION

source "$ROOT/scripts/release-profile.sh"
check "Version matches live system" grep -Fxq "VERSION_ID=\"$iso_version\"" "$AIROOT/etc/ghostos-release"
check "System metadata matches" cmp "$AIROOT/etc/ghostos-release" "$AIROOT/etc/os-release"
if [[ "$MODE" == --full ]]; then
check "ISO package input consistency" python scripts/check-unsigned-iso-inputs.py
keyring=$(mktemp -d) || exit 1
trap 'rm -rf -- "$keyring"' EXIT
check "Import project public key" gpg --batch --dearmor --output "$keyring/public.gpg" "$ROOT/keys/ghostos-release-v2.asc"

verify_signature() {
    gpgv --keyring "$keyring/public.gpg" --status-fd 1 "$1" "$2" |
        awk -v key="$KEY" '
            $2=="VALIDSIG" &&
            ($3==key || $NF==key) {valid=1}
            END {exit !valid}
        '
}

check "Repository signature" \
    verify_signature \
    "$REPO/ghostos.db.tar.gz.sig" \
    "$REPO/ghostos.db.tar.gz"

shopt -s nullglob

packages=("$REPO"/*.pkg.tar.zst)

check "Local repository inventory" python scripts/check-local-repo.py

check "Local packages exist" \
    test "${#packages[@]}" -gt 0

for pkg in "${packages[@]}"; do
    check "Signature: $(basename "$pkg")" \
        verify_signature "$pkg.sig" "$pkg"
done

else
    echo "[SKIP] Local package signatures: source-only validation (not a release gate)."
fi

# 10. RELEASE SUMMARY

echo ""
echo "=================================="
echo " Release Validation Results"
echo "=================================="
echo "Passed: $PASS"
echo "Failed: $FAIL"

if (( FAIL > 0 )); then
    echo "[BLOCKED] Resolve failed checks before building."
    exit 1
fi

echo "[SUCCESS] Validation passed ($MODE)."
echo "Runtime installation testing remains required."
