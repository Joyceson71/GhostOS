# GRUB Visitor recovery-safe deployment

Keep the console menu as default during the first hardware test. The installer
does not change EFI entries, kernels, initramfs, Plymouth or SDDM.

From the installed system, review the trusted checkout and run:
```sh
cd ~/GhostOS
sudo /usr/bin/python -I scripts/ghost-grub-theme.py stage
```
A repeated stage is safe when the existing preview and assets match exactly.
If staging reports modified files, restore before staging again. Use the full
script path under ~/GhostOS if running from another directory.
Only after a successful stage, reboot manually. Select **Preview GhostOS graphical
menu**, then select the actual GhostOS Linux entry. If rendering fails, restart
and use the original console menu. Do not select Firmware settings.

After a successful preview boot, make the graphical menu the default:
```sh
sudo /usr/bin/python -I scripts/ghost-grub-theme.py activate --preview-tested
```
To undo the change from Linux:
```sh
sudo /usr/bin/python -I scripts/ghost-grub-theme.py restore
```
The original configuration is stored at /boot/grub/ghostos-text.cfg. A subsequent
grub-mkconfig regenerates the console configuration from unchanged defaults;
restage after a kernel/configuration update. Never restore a stale kernel menu.

Source tests do not prove firmware compatibility.
