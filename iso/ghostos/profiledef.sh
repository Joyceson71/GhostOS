#!/usr/bin/env bash
# shellcheck disable=SC2034

iso_name="ghostos"
iso_label="GHOSTOS_060_ALPHA"
iso_publisher="Luna OS Project"
iso_application="Luna OS Obsidian"
iso_version="0.6.0-alpha"
install_dir="arch"
bootmodes=('bios.syslinux'
           'uefi.grub')
pacman_conf="pacman.conf"
airootfs_image_type="squashfs"
airootfs_image_tool_options=('-comp' 'zstd' '-Xcompression-level' '10' '-b' '1M')
bootstrap_tarball_compression=('zstd' '-c' '-T0' '--auto-threads=logical' '--long' '-19')
kernel_params_aarch64="clk_ignore_unused pd_ignore_unused arm64.nopauth"
file_permissions=(
  ["/etc/shadow"]="0:0:400"
  ["/root"]="0:0:750"
  ["/root/.automated_script.sh"]="0:0:755"
  ["/root/.gnupg"]="0:0:700"
  ["/usr/local/bin/choose-mirror"]="0:0:755"
  ["/usr/local/bin/Installation_guide"]="0:0:755"
  ["/usr/local/bin/livecd-sound"]="0:0:755"
)
file_permissions["/usr/local/bin/ghostos-init"]="0:0:755"
file_permissions["/usr/local/bin/ghostos-diagnostics"]="0:0:755"
file_permissions["/usr/local/bin/ghost-power"]="0:0:755"
file_permissions["/usr/local/bin/ghost-theme"]="0:0:755"
file_permissions["/usr/local/bin/luna-theme"]="0:0:755"
file_permissions["/usr/local/bin/luna-wallpaper"]="0:0:755"
file_permissions["/usr/local/bin/ghost-shell"]="0:0:755"
file_permissions["/usr/local/bin/ghost-health"]="0:0:755"
file_permissions["/usr/local/bin/ghost-install"]="0:0:755"
file_permissions["/usr/local/lib/ghostos/install-finalize"]="0:0:755"
file_permissions["/usr/local/lib/ghostos/normalize-locale"]="0:0:755"
file_permissions["/usr/local/bin/ghost-update"]="0:0:755"
file_permissions["/usr/local/bin/ghost-backup"]="0:0:755"
file_permissions["/usr/local/bin/ghost-recovery"]="0:0:755"
file_permissions["/usr/local/bin/ghost-doctor"]="0:0:755"
file_permissions["/usr/local/bin/ghost-maintenance"]="0:0:755"
file_permissions["/usr/local/bin/ghost-vm-agent"]="0:0:755"
file_permissions["/usr/local/bin/ghost-vm-check"]="0:0:755"
file_permissions["/usr/local/bin/ghost-report"]="0:0:755"
file_permissions["/usr/local/bin/ghost-session-guard"]="0:0:755"

file_permissions["/usr/local/bin/ghostos-session"]="0:0:755"

file_permissions["/usr/local/bin/ghost-control"]="0:0:755"

file_permissions["/usr/local/bin/ghost-profiles"]="0:0:755"
