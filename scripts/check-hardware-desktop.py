#!/usr/bin/env python3
"""Check hardware and desktop integration source invariants, not actual hardware."""
import configparser
import json
from pathlib import Path
import subprocess
root=Path(__file__).resolve().parents[1]
profile=root/"iso/ghostos"
a=profile/"airootfs"
packages=set((profile/"packages.x86_64").read_text().splitlines())
required={"network-manager-applet","nm-connection-editor","bluez","bluez-utils","blueman",
          "upower","power-profiles-daemon","pipewire-alsa","rtkit","wpa_supplicant","linux-firmware",
          "quickshell","gtk-layer-shell","lua","imagemagick","qt6ct","uwsm"}
assert required<=packages, required-packages
cfg=configparser.ConfigParser()
cfg.read(a/"etc/NetworkManager/conf.d/20-ghostos.conf")
assert cfg["device"]["wifi.backend"]=="wpa_supplicant"
assert cfg["main"]["dns"]=="systemd-resolved"
assert not (a/"etc/systemd/system/multi-user.target.wants/iwd.service").is_symlink()
assert (a/"etc/systemd/system/bluetooth.target.wants/bluetooth.service").is_symlink()
bar=json.loads((root/"config/waybar/config.jsonc").read_text())
assert "tray" in bar["modules-right"]
assert bar["network"]["on-click"]=="ghost-command --network"
assert 'bindcmd("CTRL + ALT + N", "ghost-command --network")' in (root/"config/hypr/hyprland.lua").read_text()
assert "GhostNetwork" in (root/"config/hypr/hyprland.lua").read_text()
assert bar["pulseaudio"]["on-click"]=="pavucontrol"
hypr=(root/"config/hypr/hyprland.lua").read_text()
assert "nm-applet --indicator" not in hypr and "blueman-applet" not in hypr
assert "dbus-update-activation-environment" in hypr
assert "bluetooth" in bar["modules-right"] and bar["bluetooth"]["on-click"]=="blueman-manager"
assert bar["network"]["on-click-right"]=="nm-connection-editor"
assert "blueman-manager" in hypr
assert 'ghost-shell menu' in hypr
shell=(root/"tools/ghost-shell").read_text()
assert "caelestia" not in shell and "flock -n 9" in shell and "Waybar already running; no duplicate started." in shell
assert "qs -n" not in shell and "waybar 9>&- &" in shell
subprocess.run(["bash","-n",str(root/"tools/ghost-shell")],check=True)
subprocess.run(["luac","-p",str(root/"config/hypr/hyprland.lua")],check=True)
assert not (root/"config/caelestia/shell.json").exists()
assert not any(p.startswith("caelestia") for p in packages)
assert (root/"config/ghostos/safe-mode").is_file()
assert not (a/"usr/share/ghostos/hyde-profile").exists()
assert not (a/"usr/share/wayland-sessions/ghostos-hyde.desktop").exists()
assert not (root/"packages/vendor/hyde.json").exists()
assert "ghost-control" in hypr
subprocess.run(["bash","-n",str(root/"tools/ghost-control")],check=True)
launcher=configparser.ConfigParser(interpolation=None)
launcher.read(a/"usr/share/applications/ghostos-control.desktop")
assert launcher["Desktop Entry"]["Exec"] == "ghost-command --center"
migration=(root/"scripts/migrate-installed-obsidian.sh").read_text()
assert migration.index("install -d -m 0755 /var/backups") < migration.index("mktemp -d /var/backups/")
assert "ghostos-control.desktop" in migration
assert bar["cpu"]["interval"] >= 5 and bar["memory"]["interval"] >= 10
assert bar["image#ghost"]["on-click-right"] == "ghost-control"
print("Obsidian-only desktop and hardware source invariants passed (static only).")

base=json.loads((root/"config/ghostos/waybar-base.json").read_text())
for name,interval in (("cpu",15),("memory",30),("network",30),("backlight",30),("custom/notifications",60)):
    assert base[name]["interval"]==interval
assert base["custom/terminal"]["on-click"]=="kitty --single-instance --instance-group ghostos-hyde-console"
print("Reduced polling cadence and shared terminal launcher verified.")
