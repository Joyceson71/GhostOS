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
          "upower","power-profiles-daemon","pipewire-alsa","wpa_supplicant","linux-firmware",
          "quickshell","lua","lua-filesystem","lua-dkjson","imagemagick","qt6ct","uwsm"}
assert required<=packages, required-packages
cfg=configparser.ConfigParser()
cfg.read(a/"etc/NetworkManager/conf.d/20-ghostos.conf")
assert cfg["device"]["wifi.backend"]=="wpa_supplicant"
assert cfg["main"]["dns"]=="systemd-resolved"
assert not (a/"etc/systemd/system/multi-user.target.wants/iwd.service").is_symlink()
assert (a/"etc/systemd/system/bluetooth.target.wants/bluetooth.service").is_symlink()
bar=json.loads((root/"config/waybar/config.jsonc").read_text())
assert "tray" in bar["modules-right"]
assert "nmtui" in bar["network"]["on-click"]
assert bar["pulseaudio"]["on-click"]=="pavucontrol"
hypr=(root/"config/hypr/hyprland.lua").read_text()
assert "nm-applet --indicator" in hypr and "blueman-applet" in hypr
assert 'ghost-shell menu' in hypr
shell=(root/"tools/ghost-shell").read_text()
assert "caelestia" not in shell and "flock -n 9" in shell and "Recovering with Waybar" in shell
subprocess.run(["bash","-n",str(root/"tools/ghost-shell")],check=True)
subprocess.run(["luac","-p",str(root/"config/hypr/hyprland.lua")],check=True)
assert not (root/"config/caelestia/shell.json").exists()
assert not any(p.startswith("caelestia") for p in packages)
assert (root/"config/ghostos/safe-mode").is_file()
import hashlib
v=a/"usr/share/ghostos/hyde-profile"
manifest=json.loads((root/"packages/vendor/hyde.json").read_text())
assert manifest["commit"]=="cc824554ac63417d58253ea6764dc0045d963dce"
actual={str(p.relative_to(v)):hashlib.sha256(p.read_bytes()).hexdigest()
        for p in v.rglob("*") if p.is_file()}
assert actual==manifest["files"],"HyDE source payload drift"
assert (v/"UPSTREAM-LICENSE").is_file()
assert (v/".local/share/hypr/hyde.lua").is_file()
for p in ("ghost-hyde-session","ghost-hyde-return"):
    subprocess.run(["bash","-n",str(root/"tools"/p)],check=True)
subprocess.run(["luac","-p",str(v/".config/hypr/hyprland.lua")],check=True)
print("Hardware and pinned HyDE integration invariants passed (static only).")
