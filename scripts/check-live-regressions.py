#!/usr/bin/env python3
"""Static regression checks for the GhostOS 0.5.2 live-boot repair."""
from pathlib import Path
import configparser
import re
import subprocess
import yaml

root = Path(__file__).resolve().parents[1]
profile = root / "iso/ghostos"
a = profile / "airootfs"
def read(p): return p.read_text()
def same(p, q): assert p.read_bytes() == q.read_bytes(), f"Overlay drift: {q}"
for rel in ("ghost-install",):
    same(root / "tools" / rel, a / "usr/local/bin" / rel)
same(root / "tools/ghost-install-finalize", a / "usr/local/lib/ghostos/install-finalize")
same(root / "branding/sddm/ghostos/Main.qml", a / "usr/share/sddm/themes/ghostos/Main.qml")
same(root / "branding/grub/obsidian/theme.txt", profile / "grub/themes/obsidian/theme.txt")
same(root / "branding/grub/obsidian/theme.txt", a / "usr/share/grub/themes/obsidian/theme.txt")
# Prevent stale or oversized boot-selection assets from returning.
from PIL import Image
for artwork in (root / "branding/grub/obsidian").glob("*.png"):
    same(artwork, profile / "grub/themes/obsidian" / artwork.name)
    same(artwork, a / "usr/share/grub/themes/obsidian" / artwork.name)
    if artwork.name.startswith("select_"):
        with Image.open(artwork) as tile:
            assert tile.height == 2, "Selection border must not consume the row height"
for p in (root / "installer/calamares").rglob("*.conf"):
    yaml.safe_load(read(p))
    same(p, a / "etc/calamares" / p.relative_to(root / "installer/calamares"))
# Calamares 3.4 requires an explicit slideshow and a complete branding descriptor.
brand = root / "installer/calamares/branding/ghostos"
branding = yaml.safe_load(read(brand / "branding.desc"))
settings = yaml.safe_load(read(root / "installer/calamares/settings.conf"))
assert settings["hide-back-and-next-during-exec"] is True
assert branding["windowSize"]=="920px,620px"
# Faithful Witness installer palette: preserve the dark, readable sidebar
# and synchronized branding, not the obsolete Obsidian color.
assert branding["style"]["SidebarBackground"] == "#101923"
assert branding["style"]["SidebarText"] == "#F4EEE3"
assert branding["style"]["SidebarTextCurrent"] == "#EBD4A3"
assert branding["style"]["SidebarBackgroundCurrent"] == "#283746"
assert settings["prompt-install"] is True and settings["disable-cancel-during-exec"] is True
assert branding["slideshow"], "Calamares will exit when slideshow is missing"
slides = branding["slideshow"] if isinstance(branding["slideshow"], list) else [branding["slideshow"]]
for asset in list(branding["images"].values()) + slides:
    assert (brand / asset).is_file(), f"Missing Calamares asset: {asset}"
    same(brand / asset, a / "etc/calamares/branding/ghostos" / asset)
same(brand / "branding.desc", a / "etc/calamares/branding/ghostos/branding.desc")
version = re.search(r'^iso_version="([^"]+)"', read(profile / "profiledef.sh"), re.M)[1]
assert f'VERSION_ID="{version}"' in read(a / "etc/ghostos-release")
same(a / "etc/ghostos-release", a / "etc/os-release")
assert version in read(a / "etc/motd")
for p in (profile / "grub/grub.cfg", profile / "grub/loopback.cfg"):
    subprocess.run(["grub-script-check", str(p)], check=True)
    assert "Text recovery" in read(p) and "systemd.unit=multi-user.target" in read(p)
assert "Text recovery" in read(profile / "syslinux/archiso_sys-linux.cfg")
desktop = configparser.ConfigParser(interpolation=None)
desktop.read(a / "usr/share/wayland-sessions/ghostos.desktop")
session = desktop["Desktop Entry"]
assert session["Exec"] == "/usr/local/bin/ghostos-session"
assert 'exec /usr/local/bin/ghost-session-guard --session' in read(a/"usr/local/bin/ghostos-session")
assert 'exec /usr/bin/ghost-session-guard --session' in read(a/"usr/local/bin/ghostos-session")
same(root/"tools/ghost-session-guard",a/"usr/local/bin/ghost-session-guard")
assert "Session=ghostos.desktop" in read(a / "etc/sddm.conf.d/ghostos.conf")
for p in (a / "usr/local/bin/ghostos-session", a / "usr/local/bin/ghostos-init",
          a / "usr/share/ghostos/live-bashrc", root / "tools/ghost-install",
          root / "tools/ghost-install-finalize"):
    subprocess.run(["bash", "-n", str(p)], check=True)
init = read(a / "usr/local/bin/ghostos-init")
assert '/run/archiso/bootmnt/arch/x86_64/airootfs.sfs' not in init
assert 'findmnt -n -o FSTYPE --target /' in init
assert 'ConditionPathIsDirectory=/run/archiso' in read(a / "etc/systemd/system/ghostos-init.service")
assert 'ghostos.direct=1' in init and '/home/ghost/.bash_profile' in init
for boot in (profile / "grub/grub.cfg", profile / "grub/loopback.cfg", profile / "syslinux/archiso_sys-linux.cfg"):
    assert read(boot).count("ghostos.direct=1") == 2
    assert "vmlinuz-linux-ghostos" in read(boot) and "initramfs-linux-ghostos.img" in read(boot)
    assert read(boot).count("ghostos.desktop=hyde") == 0
    assert "systemd.unit=multi-user.target ghostos.direct=1 copytoram=n" in read(boot)
assert not (a / "etc/skel/.bash_profile").exists(), "Live startup must not leak to installed users"
assert "openssl rand" in init and "NOPASSWD" not in init
assert not (a / "etc/skel/.bashrc").exists(), "Avoid conflicting with the bash package"
assert read(a / "etc/shadow").split(":")[1] == "!"
finalizer = read(root / "tools/ghost-install-finalize")
for live_only in ("90-ghostos-live", "10-ghostos-live.conf", "getty@tty1.service.d/autologin.conf"):
    assert live_only in finalizer
assert "/usr/lib/modules/*/vmlinuz" in finalizer
assert 'for base in linux linux-ghostos; do' in finalizer
assert 'GRUB_TOP_LEVEL="/boot/vmlinuz-linux"' in finalizer
assert 'fallback_config="/usr/share/ghostos/boot/ghostkernel-ext4-recovery.conf"' in finalizer
same(root/"boot/initramfs/ghostkernel-ext4-recovery.conf",a/"usr/share/ghostos/boot/ghostkernel-ext4-recovery.conf")
assert "linux-ghostos" in read(profile/"packages.x86_64").splitlines()
assert "default=ghostos" in read(profile/"grub/grub.cfg")
assert "DEFAULT arch" in read(profile/"syslinux/archiso_sys.cfg")
assert "49-ghostos-live-installer.rules" in init and "49-ghostos-live-installer.rules" in finalizer
assert not (a / "etc/polkit-1/rules.d/49-ghostos-live-installer.rules").exists()
rule = read(a / "usr/share/ghostos/live-installer.rules")
assert 'io.calamares.calamares.pkexec.run' in rule and 'subject.local && subject.active' in rule
assert 'subject.user == "ghost"' in rule and 'action.lookup("program") == "/usr/bin/calamares"' in rule
jobs = [j for stage in yaml.safe_load(read(root / "installer/calamares/settings.conf"))["sequence"] for j in stage.get("exec", [])]
assert "removeuser" not in jobs
assert jobs.index("unpackfs") < jobs.index("users") < jobs.index("shellprocess@ghostos-finalize") < jobs.index("bootloader")
packages = read(profile / "packages.x86_64").splitlines()
for p in ("xorg-xhost", "xorg-xauth", "openssl"): assert p in packages
# Offline boots must not block graphical.target on successful NTP.
assert not (a / "etc/systemd/system/sysinit.target.wants/systemd-time-wait-sync.service").is_symlink()
assert "time-sync.target" not in read(a / "etc/systemd/system/pacman-init.service")
assert "MENU HSHIFT 7" in read(profile / "syslinux/archiso_head.cfg")
partition = yaml.safe_load(read(root / "installer/calamares/modules/partition.conf"))
assert partition["availableFileSystemTypes"] == ["ext4"]
assert partition["allowManualPartitioning"] is False
assert partition["enableLuksAutomatedPartitioning"] is False
assert partition["lvm"]["enable"] is False
assert partition["initialPartitioningChoice"] == "none"
assert "Expected a mounted ext4 installation target" in finalizer
assert "Only plain disk partitions are supported" in finalizer
assert "/etc/sudoers.d/10-installer" in finalizer
assert "systemctl --root=/ disable" in finalizer
assert "systemctl --root=/ enable fstrim.timer" in finalizer
assert "if [[ -f /usr/lib/systemd/system/fstrim.timer ]]" in finalizer
assert "GRUB_TIMEOUT=3" in finalizer and "GRUB_TIMEOUT_STYLE=menu" in finalizer
assert "for p in Path(\"/etc/sudoers.d\")" not in finalizer
assert "GRUB_DISABLE_BOOTNEXT=true" in finalizer
bootloader = yaml.safe_load(read(root / "installer/calamares/modules/bootloader.conf"))
assert bootloader["efiBootLoader"] == "grub"
assert bootloader["installEFIFallback"] is True
assert bootloader["installHybridGRUB"] is False
assert "bootloaderEntryName" not in bootloader
resolver=a/"etc/systemd/resolved.conf.d/70-ghostos-resolver.conf"
same(root/"security/70-ghostos-resolver.conf",resolver)
cfg=configparser.ConfigParser()
cfg.read([a/"etc/systemd/resolved.conf.d/archiso.conf",resolver])
assert cfg["Resolve"]["LLMNR"]=="no"
assert cfg["Resolve"]["MulticastDNS"]=="yes"
same(root/"security/60-ghostos-hardening.conf",a/"etc/sysctl.d/60-ghostos-hardening.conf")
hardening={}
for line in read(root/"security/60-ghostos-hardening.conf").splitlines():
    if line.strip() and not line.startswith("#"):
        key,value=map(str.strip,line.split("=",1));hardening[key]=value
assert hardening=={"kernel.kptr_restrict":"1","kernel.dmesg_restrict":"1",
    "kernel.randomize_va_space":"2","fs.protected_hardlinks":"1","fs.protected_symlinks":"1",
    "fs.protected_fifos":"1","fs.protected_regular":"1"}
print("Live-boot regression checks passed (static only).")

same(root/"security/ghostos-firewall.nft",a/"etc/ghostos/firewall.nft")
same(root/"installer/systemd/ghostos-firewall.service",a/"usr/lib/systemd/system/ghostos-firewall.service")
assert "nftables" in packages
assert "systemctl --root=/ enable ghostos-firewall.service" in finalizer
assert "start ghostos-firewall.service" not in finalizer
assert not (a/"etc/systemd/system/multi-user.target.wants/ghostos-firewall.service").exists()
