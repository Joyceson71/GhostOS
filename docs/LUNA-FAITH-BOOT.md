# Luna OS — Faithful Witness boot identity

The lighthouse scene is a visual reminder of John 1:5. The GRUB menu, Plymouth
splash and SDDM login use the same image, ivory text, midnight blue and muted
gold. The displayed excerpt uses the public-domain KJV wording. The artwork is
the Faithful Witness scene from the cinematic wallpaper development branch;
its canonical copy lives at branding/boot/faithful-witness.jpg.

- GRUB uses its native menu, verse labels, selection highlight, timeout and
  plain-text fallback. The existing menu entries, kernel command lines and
  boot order remain unchanged.
- Plymouth displays scripture and a progress-dependent gold bar.
- SDDM has a one-time background fade, scripture, clock, and the same login,
  session selection and power controls. It does not run a live wallpaper loop.
- Legacy BIOS Syslinux and Calamares use matching colors and Luna branding.
- Legacy directory names and filenames are intentionally retained for existing
  references. This does not reinstall GRUB or change the running kernel.

## Reproduce (repository only)

Run from the isolated worktree, with Pillow, GRUB tools, QEMU, OVMF and mtools:

    python3 scripts/generate-grub-artwork.py
    python3 scripts/sync-profile.py --apply
    python3 scripts/sync-profile.py
    python3 scripts/check-grub-theme.py
    python3 scripts/check-grub-preview.py
    python3 scripts/check-grub-deploy.py
    grub-script-check iso/ghostos/grub/grub.cfg
    grub-script-check iso/ghostos/grub/loopback.cfg
    python3 scripts/test-grub-visitor-vm.py --screenshot /tmp/luna-grub.ppm

The VM uses a disposable FAT image and copied OVMF variables. A valid theme
must decode and execute the test menu entry; corrupt PNG artwork must fall back
to console and still execute the entry. For the greeter, run only in test mode
with an offscreen display, not against the live system:

    QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software \
      timeout 10s sddm-greeter-qt6 --test-mode --theme "$PWD/branding/sddm/ghostos"

A timeout is expected for the interactive preview; check logs for QML errors.
A passing preview does not test real authentication. The actual installed
Plymouth boot, disk-unlock prompts, Syslinux boot, Calamares installer,
physical display and rollback across a real reboot still need qualification.
Do not run the GRUB deployer against the installed system until separately
authorized. No installed boot assets are changed by the commands above.

![Actual QEMU GRUB smoke test](images/luna-faithful-witness-grub.jpg)
