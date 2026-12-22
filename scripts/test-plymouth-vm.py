#!/usr/bin/env python3
"""Exercise the repository Plymouth theme in a diskless Arch/QEMU guest.

No installed Plymouth service, boot configuration, disk or initramfs is
changed. An explicitly selected bzImage is read by QEMU; a temporary
initramfs contains only test commands, copied runtime binaries and theme.
"""
import argparse
import gzip
import json
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tempfile
import time

from PIL import Image, ImageChops, ImageStat

ROOT = Path(__file__).resolve().parents[1]
THEME = ROOT / "branding/plymouth/ghostos"
BUSYBOX = Path("/usr/lib/initcpio/busybox")
PLY = Path("/usr/lib/plymouth")

INIT = r"""#!/bin/busybox sh
set -eu
mount -t devtmpfs devtmpfs /dev
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t tmpfs tmpfs /run
mount -t tmpfs tmpfs /tmp
exec >/dev/ttyS0 2>&1
echo LUNA_PLYMOUTH_GUEST
fail() {
    echo LUNA_PLYMOUTH_FAIL
    if [ -f /tmp/plymouth.log ]; then busybox tail -80 /tmp/plymouth.log; fi
    busybox poweroff -f
}
trap fail EXIT
/usr/lib/systemd/systemd-udevd --daemon
udevadm trigger --action=add
udevadm settle --timeout=5 || :
chvt 1
plymouthd --mode=boot --tty=/dev/tty1 --ignore-serial-consoles --graphical-boot --no-boot-log
plymouth --ping
plymouth show-splash
# SimpleDRM becomes eligible after the guest-only device timeout.
busybox sleep 6
plymouth display-message --text="Checking boot services"
echo LUNA_PLYMOUTH_SPLASH
busybox sleep 4
plymouth hide-message --text="Checking boot services"
echo LUNA_PLYMOUTH_PASSWORD
plymouth ask-for-password --prompt="Test disk unlock" > /tmp/answer
[ "$(busybox cat /tmp/answer)" = "abc" ]
busybox rm /tmp/answer
echo LUNA_PLYMOUTH_PASSWORD_OK
busybox sleep 2
echo LUNA_PLYMOUTH_QUESTION
plymouth ask-question --prompt="Test recovery question" > /tmp/answer
[ "$(busybox cat /tmp/answer)" = "y" ]
busybox rm /tmp/answer
echo LUNA_PLYMOUTH_QUESTION_OK
busybox sleep 2
echo LUNA_PLYMOUTH_NORMAL
busybox sleep 3
plymouth quit
echo LUNA_PLYMOUTH_OK
trap - EXIT
busybox poweroff -f
"""


def build_initramfs(root, output):
    root.mkdir()
    for name in ("usr/bin", "usr/lib", "usr/share", "etc/plymouth", "dev", "proc",
                 "sys", "run", "tmp"):
        (root / name).mkdir(parents=True, exist_ok=True)
    for name, dest in (("bin", "usr/bin"), ("sbin", "usr/bin"), ("lib", "usr/lib"),
                       ("lib64", "usr/lib"), ("usr/lib64", "lib")):
        (root / name).symlink_to(dest)
    seen = set()

    def copy(source, dest=None):
        source = Path(source)
        target = root / str(dest or source).lstrip("/")
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            shutil.copy2(source.resolve(strict=True), target)
        return target

    def executable(path, target=None):
        path = Path(path)
        copy(path, target)
        key = path.resolve()
        if key in seen:
            return
        seen.add(key)
        result = subprocess.run(["ldd", str(path)], capture_output=True, text=True)
        if result.returncode and "not a dynamic executable" not in result.stderr:
            raise RuntimeError(result.stderr)
        for line in result.stdout.splitlines():
            if "not found" in line:
                raise RuntimeError(f"{path}: {line}")
            match = re.search(r"(/[^ ]+)\s+\(", line)
            if match:
                copy(match[1])

    executable(BUSYBOX, "/usr/bin/busybox")
    for app in ("sh", "sleep", "cat", "mkdir", "rm", "poweroff"):
        (root / "usr/bin" / app).symlink_to("busybox")
    for path in (Path("/usr/bin/mount"), Path("/usr/bin/chvt"), Path("/usr/bin/fc-match"), Path("/usr/bin/plymouthd"), Path("/usr/bin/plymouth"),
                 Path("/usr/bin/udevadm"), Path("/usr/lib/systemd/systemd-udevd"),
                 PLY / "script.so", PLY / "text.so", PLY / "details.so",
                 PLY / "label-freetype.so", PLY / "renderers/drm.so",
                 PLY / "renderers/frame-buffer.so"):
        executable(path)

    for name in ("text", "details"):
        copy(Path(f"/usr/share/plymouth/themes/{name}/{name}.plymouth"))
    copy("/usr/share/plymouth/plymouthd.defaults")
    for rule in ("50-udev-default.rules", "60-drm.rules", "60-input-id.rules", "71-seat.rules"):
        path = Path("/usr/lib/udev/rules.d") / rule
        if path.is_file():
            copy(path)
    # Do not use host theme configuration, console configuration or local keys.
    (root / "etc/plymouth/plymouthd.conf").write_text(
        "[Daemon]\nTheme=ghostos\nShowDelay=0\nDeviceTimeout=3\n")
    (root / "etc/passwd").write_text("root:x:0:0:root:/root:/bin/sh\n")
    (root / "etc/group").write_text("root:x:0:\ntty:x:5:\nvideo:x:44:\ninput:x:97:\n")
    (root / "etc/machine-id").write_text("e315c8304bda4b158866c3bf60c88341\n")
    (root / "etc/fonts").mkdir()
    (root / "etc/fonts/fonts.conf").write_text(
        '<?xml version="1.0"?>\n<fontconfig><dir>/usr/share/fonts</dir>'
        '<cachedir>/tmp/fontconfig</cachedir></fontconfig>\n')
    for font, name in (("Sans", "Plymouth.ttf"), ("Sans:style=Bold", "Plymouth-bold.ttf"),
                       ("monospace", "Plymouth-monospace.ttf"),
                       ("monospace:style=Bold", "Plymouth-monospace-bold.ttf")):
        picked = subprocess.check_output(["fc-match", "-f", "%{file}", font], text=True)
        copy(picked, "/usr/share/fonts/" + name)
    for tree in ("xkb", "locale"):
        source = Path("/usr/share/X11") / tree
        if source.is_dir():
            shutil.copytree(source, root / "usr/share/X11" / tree, symlinks=False)
    shutil.copytree(THEME, root / "usr/share/plymouth/themes/ghostos")
    (root / "init").write_text(INIT)
    (root / "init").chmod(0o755)
    raw = output.with_suffix(".cpio")
    paths = subprocess.check_output(["find", ".", "-print0"], cwd=root)
    with raw.open("wb") as archive:
        subprocess.run(["cpio", "--null", "--quiet", "-o", "-H", "newc", "--owner=0:0"],
                       input=paths, stdout=archive, cwd=root, check=True)
    with raw.open("rb") as source, gzip.open(output, "wb", compresslevel=1) as dest:
        shutil.copyfileobj(source, dest)


def qmp(monitor, command, arguments=None):
    with socket.socket(socket.AF_UNIX) as connection:
        connection.settimeout(5)
        connection.connect(str(monitor))
        with connection.makefile("rwb") as stream:
            json.loads(stream.readline())
            def call(name, args=None):
                packet = {"execute": name}
                if args is not None:
                    packet["arguments"] = args
                stream.write(json.dumps(packet).encode() + b"\n")
                stream.flush()
                while True:
                    result = json.loads(stream.readline())
                    if "error" in result:
                        raise RuntimeError(result["error"])
                    if "return" in result:
                        return result["return"]
            call("qmp_capabilities")
            return call(command, arguments)


def capture(monitor, target):
    qmp(monitor, "screendump", {"filename": str(target.resolve())})
    with target.open("rb") as img:
        assert img.readline().strip() == b"P6"
        w, h = map(int, img.readline().split())
        assert w >= 640 and h >= 480, (w, h)


def send(monitor, key):
    qmp(monitor, "send-key", {"keys": [{"type": "qcode", "data": key}], "hold-time": 70})
    time.sleep(0.18)


def verify_frames(screenshots):
    frames = {name: Image.open(screenshots / f"{name}.ppm").convert("RGB")
              for name in ("splash", "splash-next", "password-empty", "password", "question-empty", "question", "normal")}
    w, h = frames["normal"].size
    assert all(frame.size == (w, h) for frame in frames.values())
    # The top of each frame is unobscured artwork, even in prompt mode.
    # Comparing it with the size-adjusted source rejects console/fallback output.
    art = Image.open(THEME / "visitor.png").convert("RGB")
    factor = max(w / art.width, h / art.height)
    art = art.resize((int(art.width * factor), int(art.height * factor)))
    offset = (art.height - h) // 2
    art = art.crop((art.width - w, offset, art.width, offset + h))
    top = (0, 0, w, int(h * .22))
    for name, frame in frames.items():
        diff = ImageChops.difference(frame.crop(top), art.crop(top))
        assert max(ImageStat.Stat(diff).mean) < 20, f"{name}: artwork is not rendered"
    # Prompts show an opaque panel and the normal return removes it.
    x, y = int(w * .06), (h - min(int(h * .46), 240)) // 2
    panel = (x + 12, y + 5, x + min(int(w * .88), 680) - 12,
             y + min(int(h * .46), 240) - 12)
    for name in ("password", "question"):
        diff = ImageChops.difference(frames[name].crop(panel), frames["normal"].crop(panel))
        assert max(ImageStat.Stat(diff).mean) > 12, f"{name}: panel not drawn"
    assert ImageChops.difference(frames["password"].crop(panel),
                                 frames["question"].crop(panel)).getbbox(), "Prompt frames identical"
    # Before/after captures require rendered input, not only successful CLI return.
    field = (x + 12, y + int(min(int(h * .46), 240) * .40),
             x + min(int(w * .88), 680) - 12,
             y + int(min(int(h * .46), 240) * .69))
    for name in ("password", "question"):
        assert ImageChops.difference(frames[name].crop(field),
                                     frames[name + "-empty"].crop(field)).getbbox(), (
            f"{name}: entered value is not visually represented")
    # Animation above the steady progress track is separate from the fill itself.
    track_y = int(h * .82)
    beacon_area = (x, track_y - 4, x + int(w * .60), track_y)
    assert ImageChops.difference(frames["splash"].crop(beacon_area),
                                 frames["splash-next"].crop(beacon_area)).getbbox(), "Beacon never changes"


def boot(kernel, screenshots):
    with tempfile.TemporaryDirectory(prefix="luna-plymouth-vm-") as tmp:
        base = Path(tmp)
        initrd, serial, monitor = base/"test.img", base/"serial.log", base/"qmp.sock"
        build_initramfs(base/"root", initrd)
        screenshots = screenshots or base/"screenshots"
        screenshots.mkdir(parents=True, exist_ok=True)
        cmd = ["qemu-system-x86_64", "-machine", "q35,accel=tcg", "-m", "768",
               "-kernel", str(kernel.resolve()), "-initrd", str(initrd),
               "-append", "quiet splash rdinit=/init console=tty1 console=ttyS0 vga=0x315",
               "-vga", "std", "-display", "none", "-net", "none", "-no-reboot",
               "-serial", "file:"+str(serial), "-monitor", "none",
               "-qmp", "unix:"+str(monitor)+",server=on,wait=off"]
        with (base/"qemu.log").open("wb") as log:
            vm = subprocess.Popen(cmd, stdout=log, stderr=log)
            def wait_for(marker, timeout=40):
                deadline = time.monotonic() + timeout
                while time.monotonic() < deadline:
                    data = serial.read_text(errors="replace") if serial.exists() else ""
                    if "LUNA_PLYMOUTH_FAIL" in data:
                        raise RuntimeError("Guest reported a failure")
                    if marker in data:
                        return
                    if vm.poll() is not None:
                        break
                    time.sleep(.15)
                raise RuntimeError(f"Missing VM marker: {marker}")
            try:
                wait_for("LUNA_PLYMOUTH_SPLASH")
                capture(monitor, screenshots/"splash.ppm")
                time.sleep(.45)
                capture(monitor, screenshots/"splash-next.ppm")
                wait_for("LUNA_PLYMOUTH_PASSWORD")
                time.sleep(.8)
                capture(monitor, screenshots/"password-empty.ppm")
                for key in "abc":
                    send(monitor, key)
                time.sleep(.65)
                capture(monitor, screenshots/"password.ppm")
                send(monitor, "ret")
                wait_for("LUNA_PLYMOUTH_PASSWORD_OK")
                wait_for("LUNA_PLYMOUTH_QUESTION")
                time.sleep(.8)
                capture(monitor, screenshots/"question-empty.ppm")
                send(monitor, "y")
                time.sleep(.65)
                capture(monitor, screenshots/"question.ppm")
                send(monitor, "ret")
                wait_for("LUNA_PLYMOUTH_QUESTION_OK")
                wait_for("LUNA_PLYMOUTH_NORMAL")
                capture(monitor, screenshots/"normal.ppm")
                wait_for("LUNA_PLYMOUTH_OK")
                verify_frames(screenshots)
                print("PASS: diskless Plymouth VM splash, password input, question input and normal return")
            except Exception:
                print(serial.read_text(errors="replace") if serial.exists() else "No serial output")
                print((base/"qemu.log").read_text(errors="replace"))
                raise
            finally:
                if vm.poll() is None:
                    vm.terminate()
                    try:
                        vm.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        vm.kill()
                        vm.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kernel", type=Path, required=True, help="Read-only Linux bzImage for VM use")
    parser.add_argument("--screenshots", type=Path, help="Save real VM framebuffer PPMs here")
    args = parser.parse_args()
    if not args.kernel.is_file():
        parser.error("A readable kernel image is required.")
    boot(args.kernel, args.screenshots)
