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
          "caelestia-shell","caelestia-cli","quickshell","qt6-m3shapes-git","libcava",
          "ttf-rubik-vf","python-materialyoucolor"}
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
assert 'ghost-shell caelestia' in hypr and 'ghost-shell menu' in hypr
shell=(root/"tools/ghost-shell").read_text()
assert "qs -n -c caelestia" in shell and "flock -n 9" in shell and "Recovering with Waybar" in shell
subprocess.run(["bash","-n",str(root/"tools/ghost-shell")],check=True)
subprocess.run(["luac","-p",str(root/"config/hypr/hyprland.lua")],check=True)
cael=json.loads((root/"config/caelestia/shell.json").read_text())
assert cael["general"]["apps"]["terminal"]==["kitty"]
assert not cael["background"]["enabled"]
assert (root/"config/ghostos/safe-mode").is_file()
vendor=json.loads((root/"packages/vendor/caelestia.json").read_text())
assert {x["name"] for x in vendor}=={"caelestia-shell","caelestia-cli","qt6-m3shapes-git","libcava","ttf-rubik-vf","python-materialyoucolor"}
for item in vendor:
    assert item["name"] in packages
    assert len(item["sha256"])==64 and len(item["upstream_signature_sha256"])==64
    assert item["primary_key"]=="67BF8CA6DA181643C9723B4ED6C9442437365605"
    assert item["url"].startswith("https://geo-mirror.chaotic.cx/chaotic-aur/x86_64/")
print("Hardware and Caelestia integration invariants passed (static only).")
