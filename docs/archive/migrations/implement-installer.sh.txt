#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

AIROOT="$ROOT/iso/ghostos/airootfs"
INSTALL="$ROOT/installer/calamares"
BACKUP="$HOME/.ghostos-backups/installer-$(date +%s)"

echo "=================================="
echo " GhostInstall Alpha"
echo " GhostOS Obsidian Installer"
echo "=================================="

# 1. BACKUP

mkdir -p "$BACKUP"

cp -a installer config scripts "$BACKUP/"

echo "[OK] Backup: $BACKUP"

# 2. EXTRACT CALAMARES PACKAGE TEMPLATES

PKG=$(find repo/x86_64 -maxdepth 1 \
    -name 'calamares-[0-9]*.pkg.tar.zst' \
    -print -quit)

test -n "$PKG"

TEMP=$(mktemp -d)

trap 'rm -rf "$TEMP"' EXIT

bsdtar -xf "$PKG" -C "$TEMP"

echo "[OK] Calamares package extracted"

mkdir -p "$INSTALL/modules"
mkdir -p "$INSTALL/branding/ghostos"

# Import default module configurations.

if [[ -d "$TEMP/usr/share/calamares/modules" ]]; then
    cp -an "$TEMP/usr/share/calamares/modules/." \
        "$INSTALL/modules/"
fi

# Verify required modules actually exist.

for module in welcome locale keyboard \
    partition users summary mount unpackfs \
    machineid fstab localecfg bootloader \
    removeuser shellprocess umount finished; do

    if [[ ! -d "$TEMP/usr/lib/calamares/modules/$module" ]]; then
        echo "[ERROR] Missing Calamares module: $module"
        exit 1
    fi

    echo "[OK] Module: $module"
done

# 3. INSTALLATION SEQUENCE

cat > "$INSTALL/settings.conf" <<'EOF'
---
modules-search: [ local ]

instances:
  - id: ghostos-finalize
    module: shellprocess
    config: ghostos-finalize.conf

sequence:
  - show:
      - welcome
      - locale
      - keyboard
      - partition
      - users
      - summary

  - exec:
      - partition
      - mount
      - unpackfs
      - machineid
      - fstab
      - locale
      - keyboard
      - localecfg
      - users
      - removeuser
      - shellprocess@ghostos-finalize
      - bootloader
      - umount

  - show:
      - finished

branding: ghostos

prompt-install: true
dont-chroot: false
oem-setup: false
disable-cancel: false
disable-cancel-during-exec: true
quit-at-end: true
EOF

# 4. WELCOME REQUIREMENTS

cat > "$INSTALL/modules/welcome.conf" <<'EOF'
---
showSupportUrl: false
showKnownIssuesUrl: false
showReleaseNotesUrl: false

requirements:
    requiredStorage: 25
    requiredRam: 2

    check:
        - storage
        - ram
        - root

    required:
        - storage
        - ram
        - root
EOF

# 5. PARTITIONING

cat > "$INSTALL/modules/partition.conf" <<'EOF'
---
efiSystemPartition: "/boot/efi"
efiSystemPartitionSize: 512M

defaultFileSystemType: "ext4"

availableFileSystemTypes:
    - "ext4"

userSwapChoices:
    - none

drawNestedPartitions: true
alwaysShowPartitionLabels: true
allowManualPartitioning: true
EOF

# 6. EXTRACT THE GHOSTOS FILESYSTEM

cat > "$INSTALL/modules/unpackfs.conf" <<'EOF'
---
unpack:
    - source: "/run/archiso/bootmnt/arch/x86_64/airootfs.sfs"
      sourcefs: squashfs
      destination: ""
EOF

# 7. USER CONFIGURATION

cat > "$INSTALL/modules/users.conf" <<'EOF'
---
defaultGroups:
    - wheel
    - audio
    - video
    - storage

autologinGroup: autologin

sudoersGroup: wheel

setRootPassword: false
doAutologin: false

passwordRequirements:
    minLength: 8
    maxLength: -1

allowWeakPasswords: false
allowWeakPasswordsDefault: false
EOF

# Remove the temporary live account.

cat > "$INSTALL/modules/removeuser.conf" <<'EOF'
---
username: ghost
EOF

# 8. BOOTLOADER

cat > "$INSTALL/modules/bootloader.conf" <<'EOF'
---
efiBootLoader: grub
efiBootloaderId: GhostOS
bootloaderEntryName: GhostOS

grubInstall: grub-install
grubMkconfig: grub-mkconfig
grubCfg: /boot/grub/grub.cfg
EOF

# 9. TARGET SYSTEM FINALIZATION

mkdir -p "$AIROOT/usr/local/lib/ghostos"

cat > tools/ghost-install-finalize <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

test "$(id -u)" -eq 0
test -f /etc/ghostos-release

# Never execute on the running live filesystem.

if findmnt -n -o FSTYPE / | grep -Eq '^(overlay|squashfs)$'; then
    echo "Refusing to finalize live environment."
    exit 1
fi

echo "Finalizing installed GhostOS"

# Remove live startup behavior.

systemctl disable ghostos-init.service || true
systemctl disable choose-mirror.service || true
systemctl disable pacman-init.service || true
systemctl disable livecd-talk.service || true
systemctl disable livecd-alsa-unmuter.service || true

# Disable inherited live autologin.

if [[ -d /etc/sddm.conf.d ]]; then
    for file in /etc/sddm.conf.d/*.conf; do
        [[ -f "$file" ]] || continue

        sed -i \
            -e '/^[[:space:]]*User=ghost$/d' \
            -e '/^[[:space:]]*Relogin=true$/d' \
            "$file"
    done
fi

mkdir -p /etc/sddm.conf.d

cat > /etc/sddm.conf.d/99-ghostos-installed.conf <<'SDDM'
[Autologin]
User=
Session=
Relogin=false

[Theme]
Current=ghostos
SDDM

# Remove any sudo configuration created
# specifically for the temporary live user.

if [[ -d /etc/sudoers.d ]]; then
    python - <<'PY'
from pathlib import Path
import re

for p in Path("/etc/sudoers.d").iterdir():
    if not p.is_file():
        continue

    try:
        lines = p.read_text().splitlines()
    except UnicodeError:
        continue

    cleaned = [
        line for line in lines
        if not re.match(r"^\s*ghost\s+", line)
    ]

    if cleaned != lines:
        p.write_text("\n".join(cleaned) + "\n")
PY
fi

visudo -c

# Initialize the installed package trust database.

pacman-key --init
pacman-key --populate archlinux ghostos

# Remove build-only repository definitions.

if [[ -f /etc/pacman.conf ]]; then
    sed -i \
        '/^# BEGIN GHOSTOS REPO$/,/^# END GHOSTOS REPO$/d' \
        /etc/pacman.conf
fi

# Replace live initramfs hooks.

cat > /etc/mkinitcpio.conf <<'INITRAMFS'
MODULES=()
BINARIES=()
FILES=()

HOOKS=(base udev plymouth autodetect microcode modconf kms keyboard keymap consolefont block filesystems fsck)
INITRAMFS

# Remove inherited initramfs drop-ins that
# explicitly load Archiso live-boot hooks.

if [[ -d /etc/mkinitcpio.conf.d ]]; then
    for file in /etc/mkinitcpio.conf.d/*.conf; do
        [[ -f "$file" ]] || continue

        if grep -Eq 'HOOKS=.*archiso' "$file"; then
            rm -f "$file"
        fi
    done
fi

# Configure installed GRUB branding.

mkdir -p /etc/default

cat > /etc/default/grub <<'GRUB'
GRUB_DEFAULT=0
GRUB_TIMEOUT=5
GRUB_DISTRIBUTOR="GhostOS"
GRUB_CMDLINE_LINUX_DEFAULT="quiet splash loglevel=3"
GRUB_CMDLINE_LINUX=""
GRUB_DISABLE_OS_PROBER=true
GRUB
EOF_GRUB_PLACEHOLDER
EOF

# Complete finalization script.

sed -i '/^EOF_GRUB_PLACEHOLDER$/d' \
    tools/ghost-install-finalize

cat >> tools/ghost-install-finalize <<'EOF'

# Verify kernel availability.

test -s /boot/vmlinuz-linux

mkinitcpio -P

# Enable installed system services.

systemctl enable NetworkManager.service
systemctl enable sddm.service

systemctl set-default graphical.target

echo "installed" > /etc/ghostos-install-state

echo "[OK] GhostOS installed system prepared"
EOF

chmod +x tools/ghost-install-finalize

install -Dm755 tools/ghost-install-finalize \
    "$AIROOT/usr/local/lib/ghostos/install-finalize"

# 10. CALAMARES FINALIZATION JOB

cat > "$INSTALL/modules/ghostos-finalize.conf" <<'EOF'
---
dontChroot: false

timeout: 1800

script:
    - "/usr/local/lib/ghostos/install-finalize"
EOF

# 11. INSTALLER LAUNCHER

cat > tools/ghost-install <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

if [[ ! -f /etc/ghostos-release ]]; then
    echo "GhostInstall requires GhostOS."
    exit 1
fi

if [[ -f /etc/ghostos-install-state ]]; then
    echo "GhostOS is already installed."
    exit 1
fi

IMAGE="/run/archiso/bootmnt/arch/x86_64/airootfs.sfs"

if [[ ! -f "$IMAGE" ]]; then
    echo "Live installation image not found."
    exit 1
fi

echo "GhostInstall experimental installer"
echo "Back up all important data before proceeding."

exec pkexec /usr/bin/calamares
EOF

chmod +x tools/ghost-install

install -Dm755 tools/ghost-install \
    "$AIROOT/usr/local/bin/ghost-install"

# 12. APPLICATION ENTRY

mkdir -p installer/desktop

cat > installer/desktop/ghostos-installer.desktop <<'EOF'
[Desktop Entry]
Type=Application
Name=Install GhostOS (Experimental)
Comment=Install GhostOS Obsidian
Exec=ghost-install
Icon=ghostos
Terminal=false
Categories=System;
NoDisplay=true
EOF

# Keep hidden until VM validation.
# The installer can be started using ghost-install.

install -Dm644 \
    installer/desktop/ghostos-installer.desktop \
    "$AIROOT/usr/share/applications/ghostos-installer.desktop"

# 13. REQUIRED PACKAGES

for pkg in grub efibootmgr \
    squashfs-tools rsync \
    dosfstools e2fsprogs \
    gptfdisk parted \
    sudo linux linux-firmware \
    mkinitcpio networkmanager \
    sddm plymouth polkit; do

    if ! pacman -Si "$pkg" >/dev/null 2>&1; then
        echo "[ERROR] Package unavailable: $pkg"
        exit 1
    fi

    grep -Fxq "$pkg" packages/system.txt ||
        echo "$pkg" >> packages/system.txt

done

# 14. DEPLOY INSTALLER CONFIGURATION

mkdir -p "$AIROOT/etc/calamares"

cp -a "$INSTALL/." "$AIROOT/etc/calamares/"

for path in \
    /usr/local/bin/ghost-install \
    /usr/local/lib/ghostos/install-finalize; do

    permission="file_permissions[\"$path\"]=\"0:0:755\""

    grep -Fxq "$permission" \
        iso/ghostos/profiledef.sh ||
        printf '%s\n' "$permission" \
        >> iso/ghostos/profiledef.sh

done

# 15. VALIDATE SCRIPTS

bash -n tools/ghost-install
bash -n tools/ghost-install-finalize

# 16. PREPARE ISO

./scripts/prepare-iso.sh

# Check deployment after preparation.

test -s "$AIROOT/etc/calamares/settings.conf"
test -s "$AIROOT/etc/calamares/modules/unpackfs.conf"
test -s "$AIROOT/etc/calamares/modules/ghostos-finalize.conf"

echo ""
echo "=== INSTALLATION SEQUENCE ==="

cat "$AIROOT/etc/calamares/settings.conf"

echo ""
echo "=== LIVE ACCOUNT CONFIGURATION ==="

grep -n '^ghost:' "$AIROOT/etc/passwd" \
    2>/dev/null || true

echo ""
echo "=== LIVE SUDO CONFIGURATION ==="

find "$AIROOT/etc/sudoers.d" \
    -maxdepth 1 -type f -print 2>/dev/null || true

echo ""
echo "=== INITRAMFS CONFIGURATION ==="

find "$AIROOT/etc/mkinitcpio.d" \
    -maxdepth 1 -type f -print 2>/dev/null || true

echo ""
echo "=================================="
echo " GhostInstall source prepared"
echo " VM installation testing required"
echo " Backup: $BACKUP"
echo "=================================="

git status --short

