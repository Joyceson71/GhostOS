# Luna OS — Faithful Witness boot identity

The lighthouse scene is a visual reminder of John 1:5. The GRUB menu, Plymouth
splash and SDDM login use the same image, ivory text, midnight blue and muted
gold. The displayed excerpt uses the public-domain KJV wording. The artwork is
the Faithful Witness scene from the cinematic wallpaper development branch;
its canonical copy lives at branding/boot/faithful-witness.jpg.

- GRUB uses its native menu, verse labels, selection highlight, timeout and
  plain-text fallback. The existing menu entries, kernel command lines and
  boot order remain unchanged.
- Plymouth displays scripture, a gentle title fade, an animated gold beacon and a progress-dependent bar. Native password and question prompts temporarily replace the title and restore it once input finishes.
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
Plymouth boot and physical disk decryption, Syslinux boot, Calamares installer,
physical display and rollback across a real reboot still need qualification.
Do not run the GRUB deployer against the installed system until separately
authorized. No installed boot assets are changed by the commands above.

![Actual QEMU GRUB smoke test](images/luna-faithful-witness-grub.jpg)

## Boot refinement

The GRUB heading now uses the bundled 32px font; gfxterm explicitly uses the
16px terminal font so the larger heading also works at 640×480. The menu is
wider for long kernel entries, and the ISO enables its graphical theme only
after successful font, video and background decoding. Actual boot entry
commands, defaults and kernel parameters remain unchanged.

The runtime VM test now drives the keyboard through a long compact menu and
selects the real plain-text recovery configuration. The screenshots below
show the disposable QEMU menu and the mocked SDDM greeter, not the physical
installed system.

![Actual 640x480 QEMU menu](images/luna-faithful-witness-grub-compact.jpg)

SDDM now guards pending authentication from duplicate clicks, clears the
password and restores credential focus after a failed attempt, disables
unavailable actions, and provides a scrollable responsive form. Its
keyboard focus indicators stay legible over the artwork. The offscreen
mock tests cover six viewport sizes, invalid/missing session choices,
retry handling, duplicate submissions and power capability boundaries.

![Mock SDDM 1280x720](images/luna-faithful-witness-sddm.jpg)

![Mock SDDM 640x480](images/luna-faithful-witness-sddm-compact.jpg)

Plymouth only rescales the progress bar when its integer pixel width changes,
avoiding redundant image work. The original artwork is cover-scaled, and the
20 Hz animation changes a small progress-edge beacon rather than rendering
a moving background. Messages, password prompts and ordinary questions use
the native Plymouth callbacks; passwords are represented by a bounded mask
and never passed as text to the theme. The title and scripture return after
the prompt.

### Diskless Plymouth runtime qualification

Run on Arch Linux with Plymouth, an accessible Linux bzImage, QEMU, mkinitcpio
BusyBox, cpio, fontconfig and Python Pillow installed:

    python3 scripts/test-plymouth-vm.py --kernel /boot/vmlinuz-linux \
      --screenshots /tmp/luna-plymouth-preview

The test builds a temporary initramfs and directly boots the selected kernel
inside QEMU with no disk or network. It checks the artwork against actual
framebuffer captures, the animated beacon, the synthetic password and
ordinary question round trips, prompt visibility, and return to the normal
splash. It creates no installed boot configuration or changes to your
running kernel. The example uses only disposable test input, not a real
disk-unlock password.

![Actual QEMU Plymouth splash](images/luna-faithful-witness-plymouth-splash.jpg)

![Actual QEMU Plymouth masked synthetic password](images/luna-faithful-witness-plymouth-password.jpg)

![Actual QEMU Plymouth synthetic recovery question](images/luna-faithful-witness-plymouth-question.jpg)

![Actual QEMU Plymouth restored splash](images/luna-faithful-witness-plymouth-normal.jpg)

This qualifies the repository theme with a guest Linux kernel and software
emulation at 800×600; it does not qualify the real laptop's bootloader,
installed initramfs, hardware graphics, encrypted volumes or actual SDDM
authentication. No physical reboot was needed.

Run the screen-free greeter test on a host with Qt Quick Test and Controls:

    QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software \
      /usr/lib/qt6/bin/qmltestrunner -input tests/boot -o -,txt

Capture the compact GRUB menu and test recovery navigation:

    python3 scripts/test-grub-visitor-vm.py --screenshot /tmp/luna-grub.ppm \
      --compact-screenshot /tmp/luna-grub-compact.ppm
