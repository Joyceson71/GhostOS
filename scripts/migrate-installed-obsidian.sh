#!/usr/bin/env bash
# Run on an already installed GhostOS, not the live ISO. No package removal or grub-install.
set -euo pipefail
[[ $EUID == 0 ]] || { echo "Run with sudo."; exit 1; }
[[ $(cat /etc/ghostos-install-state 2>/dev/null) == installed ]] || exit 1
[[ -s /boot/grub/grub.cfg && -s /boot/vmlinuz-linux ]] || exit 1
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
a="$repo/iso/ghostos/airootfs"
# Arch does not necessarily provide /var/backups on a fresh install.
if [[ ! -e /var/backups ]]; then
    install -d -m 0755 /var/backups
fi
[[ -d /var/backups && ! -L /var/backups ]] || { echo "Unsafe backup directory." >&2; exit 1; }
[[ "$(stat -c %u /var/backups)" == 0 ]] || { echo "Backup directory must be root-owned." >&2; exit 1; }
mode=$(stat -c %a /var/backups)
(( (8#$mode & 0022) == 0 )) || { echo "Backup directory must not be group/world-writable." >&2; exit 1; }
exec 9>/var/backups/.ghostos-obsidian.lock
flock -n 9 || { echo "Another Obsidian migration is running." >&2; exit 1; }
backup=$(mktemp -d /var/backups/ghostos-obsidian.XXXXXXXX)
chmod 700 "$backup"
paths=(/etc/default/grub /boot/grub/grub.cfg /usr/share/grub/themes/obsidian/theme.txt
       /usr/local/bin/ghostos-session /usr/local/bin/ghost-health
       /usr/local/bin/ghost-control /usr/local/bin/ghost-theme /usr/local/bin/ghost-shell
       /usr/local/bin/ghost-wallpaper /usr/local/bin/ghost-fetch /usr/local/bin/ghost-render-wallpaper /usr/local/bin/ghost-palette /usr/local/bin/ghost-wallpaper-cache /usr/share/applications/ghostos-control.desktop
       /usr/local/bin/ghost-hyde-session
       /usr/local/bin/ghost-hyde-return /usr/share/wayland-sessions/ghostos-hyde.desktop
       /usr/share/ghostos/hyde-profile)
# The theme uses additional styled-box assets. Back up each touched file.
theme_assets=(background.png celestial-emblem.png)
for slice in nw n ne w c e sw s se; do
    theme_assets+=("select_$slice.png" "panel_$slice.png" "scroll_track_$slice.png" "scroll_thumb_$slice.png")
done
for asset in "${theme_assets[@]}"; do
    test -s "$repo/branding/grub/obsidian/$asset"
    paths+=("/usr/share/grub/themes/obsidian/$asset")
done
for p in "${paths[@]}"; do
    if [[ "$p" != /usr/share/ghostos/hyde-profile && -d "$p" && ! -L "$p" ]]; then
        echo "Expected a file at $p" >&2; exit 1
    fi
    if [[ -e "$p" || -L "$p" ]]; then cp -a --parents "$p" "$backup"; fi
done
for name in ghostos-session ghost-health ghost-control ghost-theme ghost-shell ghost-wallpaper ghost-fetch ghost-render-wallpaper ghost-palette ghost-wallpaper-cache; do
    bash -n "$a/usr/local/bin/$name"
done
test -s "$a/usr/share/applications/ghostos-control.desktop"
test -s "$repo/branding/grub/obsidian/theme.txt"
candidate=$(mktemp /boot/grub/.ghostos-cfg.XXXXXXXX)
# Restore only paths this invocation attempted to change, in reverse order.
touched=()
rollback() {
    rc=$?
    trap - EXIT
    trap '' INT TERM
    if (( rc != 0 )); then
        failed=0
        for ((i=${#touched[@]}-1; i>=0; i--)); do
            p=${touched[i]}
            if [[ "$p" == /usr/share/ghostos/hyde-profile ]]; then
                # The directory is moved, never recursively deleted.
                retired="$backup/retired-hyde-profile"
                if [[ -e "$retired" || -L "$retired" ]]; then
                    if [[ -e "$p" || -L "$p" ]] || ! mv -T -- "$retired" "$p"; then
                        echo "Could not restore $p" >&2
                        failed=1
                    fi
                fi
            elif [[ -e "$backup$p" || -L "$backup$p" ]]; then
                if ! rm -f -- "$p" || ! cp -aT -- "$backup$p" "$p"; then
                    echo "Could not restore $p" >&2
                    failed=1
                fi
            elif ! rm -f -- "$p"; then
                echo "Could not remove newly created $p" >&2
                failed=1
            fi
        done
        if (( failed )); then
            echo "Rollback incomplete; recover from $backup" >&2
        else
            echo "Update failed; restored original files from $backup" >&2
        fi
    fi
    rm -f -- "$candidate"
    exit "$rc"
}
trap rollback EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
# Preserve all unrelated GRUB options, including root and device discovery.
touched+=(/etc/default/grub)
sed -E -i '/^GRUB_TIMEOUT=/d; /^GRUB_TIMEOUT_STYLE=/d; /^GRUB_DISABLE_BOOTNEXT=/d; /^GRUB_DISABLE_RECOVERY=/d; /^(export )?GRUB_CMDLINE_LINUX_RECOVERY=/d' /etc/default/grub
printf '\nGRUB_TIMEOUT=3\nGRUB_TIMEOUT_STYLE=menu\nGRUB_DISABLE_BOOTNEXT=true\nGRUB_DISABLE_RECOVERY=false\nexport GRUB_CMDLINE_LINUX_RECOVERY="systemd.unit=multi-user.target"\n' >> /etc/default/grub
for asset in "${theme_assets[@]}"; do
    touched+=("/usr/share/grub/themes/obsidian/$asset")
    install -m 0644 "$repo/branding/grub/obsidian/$asset" "/usr/share/grub/themes/obsidian/$asset"
done
touched+=(/usr/share/grub/themes/obsidian/theme.txt)
install -m 0644 "$repo/branding/grub/obsidian/theme.txt" /usr/share/grub/themes/obsidian/theme.txt
grub-mkconfig -o "$candidate"
grub-script-check "$candidate"
grep -Eq '^[[:space:]]*linux[[:space:]].*vmlinuz-linux.*root=' "$candidate"
grep -q 'systemd.unit=multi-user.target' "$candidate"
for name in ghostos-session ghost-health ghost-control ghost-theme ghost-shell ghost-wallpaper ghost-fetch ghost-render-wallpaper ghost-palette ghost-wallpaper-cache; do
    touched+=("/usr/local/bin/$name")
    install -m 0755 "$a/usr/local/bin/$name" "/usr/local/bin/$name"
done
touched+=(/usr/share/applications/ghostos-control.desktop)
install -m 0644 "$a/usr/share/applications/ghostos-control.desktop" /usr/share/applications/ghostos-control.desktop
# The old profile is already backed up; keep personal home directories intact.
touched+=(/usr/local/bin/ghost-hyde-session /usr/local/bin/ghost-hyde-return /usr/share/wayland-sessions/ghostos-hyde.desktop)
rm -f /usr/local/bin/ghost-hyde-session /usr/local/bin/ghost-hyde-return /usr/share/wayland-sessions/ghostos-hyde.desktop
if [[ -d /usr/share/ghostos/hyde-profile || -L /usr/share/ghostos/hyde-profile ]]; then
    touched+=(/usr/share/ghostos/hyde-profile)
    mv /usr/share/ghostos/hyde-profile "$backup/retired-hyde-profile"
fi
chmod --reference=/boot/grub/grub.cfg "$candidate"
touched+=(/boot/grub/grub.cfg)
mv -f "$candidate" /boot/grub/grub.cfg
sync
echo "OBSIDIAN_SYSTEM_UPDATE_OK: $backup"
echo "Reboot manually when ready. Existing packages and personal settings were preserved."
