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
backup=$(mktemp -d /var/backups/ghostos-obsidian.XXXXXXXX)
chmod 700 "$backup"
paths=(/etc/default/grub /boot/grub/grub.cfg /usr/share/grub/themes/obsidian/theme.txt
       /usr/local/bin/ghostos-session /usr/local/bin/ghost-health
       /usr/local/bin/ghost-control /usr/share/applications/ghostos-control.desktop
       /usr/local/bin/ghost-hyde-session
       /usr/local/bin/ghost-hyde-return /usr/share/wayland-sessions/ghostos-hyde.desktop
       /usr/share/ghostos/hyde-profile)
for p in "${paths[@]}"; do
    if [[ -e "$p" ]]; then cp -a --parents "$p" "$backup"; fi
done
candidate=$(mktemp /boot/grub/.ghostos-cfg.XXXXXXXX)
rollback() {
    rc=$?
    trap - EXIT
    if (( rc != 0 )); then
        for p in "${paths[@]}"; do
            if [[ -e "$backup$p" ]]; then cp -a "$backup$p" "$(dirname "$p")/"; fi
        done
        for p in /usr/local/bin/ghost-control /usr/share/applications/ghostos-control.desktop; do
            if [[ ! -e "$backup$p" ]]; then rm -f "$p"; fi
        done
        echo "Update failed; restored original files from $backup" >&2
    fi
    rm -f "$candidate"
    exit "$rc"
}
trap rollback EXIT
# Preserve all unrelated GRUB options, including root and device discovery.
sed -E -i '/^GRUB_TIMEOUT=/d; /^GRUB_DISABLE_RECOVERY=/d; /^(export )?GRUB_CMDLINE_LINUX_RECOVERY=/d' /etc/default/grub
printf '\nGRUB_TIMEOUT=8\nGRUB_DISABLE_RECOVERY=false\nexport GRUB_CMDLINE_LINUX_RECOVERY="systemd.unit=multi-user.target"\n' >> /etc/default/grub
install -m 0644 "$repo/branding/grub/obsidian/theme.txt" /usr/share/grub/themes/obsidian/theme.txt
grub-mkconfig -o "$candidate"
grub-script-check "$candidate"
grep -Eq '^[[:space:]]*linux[[:space:]].*vmlinuz-linux.*root=' "$candidate"
grep -q 'systemd.unit=multi-user.target' "$candidate"
for name in ghostos-session ghost-health ghost-control; do
    bash -n "$a/usr/local/bin/$name"
    install -m 0755 "$a/usr/local/bin/$name" "/usr/local/bin/$name"
done
install -m 0644 "$a/usr/share/applications/ghostos-control.desktop" /usr/share/applications/ghostos-control.desktop
# The old profile is already backed up; keep personal home directories intact.
rm -f /usr/local/bin/ghost-hyde-session /usr/local/bin/ghost-hyde-return /usr/share/wayland-sessions/ghostos-hyde.desktop
if [[ -d /usr/share/ghostos/hyde-profile ]]; then mv /usr/share/ghostos/hyde-profile "$backup/retired-hyde-profile"; fi
chmod --reference=/boot/grub/grub.cfg "$candidate"
mv -f "$candidate" /boot/grub/grub.cfg
sync
echo "OBSIDIAN_SYSTEM_UPDATE_OK: $backup"
echo "Reboot manually when ready. Existing packages and personal settings were preserved."
