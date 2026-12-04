#!/usr/bin/env python3
"""Exercise the isolated Visitor deployer on a disposable filesystem."""
import importlib.util
from pathlib import Path
import tempfile

repo = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("visitor",repo/"scripts/ghost-grub-theme.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
BASE = b"""set default=0
set timeout=8
set timeout_style=menu
terminal_output console
menuentry 'GhostOS Linux' {
    linux /boot/vmlinuz-linux root=UUID=example rw quiet splash
    initrd /boot/initramfs-linux.img
}
menuentry 'Firmware settings' {
    fwsetup
}
"""

def reject(call):
    try:
        call()
    except (ValueError,OSError):
        return
    raise AssertionError("Expected refusal")

with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    grub = root/"boot/grub"
    grub.mkdir(parents=True)
    active = grub/"grub.cfg"
    active.write_bytes(BASE)
    active.chmod(0o600)
    staged, trial, full = m.variants(BASE)
    assert staged.startswith(BASE) and trial.startswith(BASE) and full.startswith(BASE)
    assert b"terminal_output gfxterm" not in staged
    assert b"set timeout=-1" in trial and b"set timeout=-1" not in full
    assert b"Return to plain-text boot menu" in full
    assert b'if background_image "$prefix/ghostos-visitor/background.png"; then' in full
    assert full.index(b"if background_image") < full.index(b"set theme=")
    reject(lambda: m.variants(BASE.replace(b"terminal_output console",b"terminal_output gfxterm")))
    reject(lambda: m.variants(BASE.replace(b"vmlinuz-linux",b"unknown")))
    reject(lambda: m.variants(staged))
    m.deploy(root,repo,"stage")
    assert active.read_bytes()==staged
    assert (grub/"ghostos-text.cfg").read_bytes()==BASE
    assert (grub/"ghostos-visitor.cfg").read_bytes()==trial
    for name,data in m.assets(repo).items():
        assert (grub/"ghostos-visitor"/name).read_bytes()==data
    assert m.deploy(root,repo,"stage")=="stage"
    assert active.read_bytes()==staged
    png=grub/"ghostos-visitor/background.png"
    png.write_bytes(b"broken")
    reject(lambda: m.deploy(root,repo,"stage"))
    reject(lambda: m.deploy(root,repo,"activate"))
    assert active.read_bytes()==staged
    png.write_bytes(m.assets(repo)["background.png"])
    preview=grub/"ghostos-visitor.cfg"
    preview.write_bytes(trial+b"\n# changed\n")
    reject(lambda: m.deploy(root,repo,"activate"))
    preview.write_bytes(trial)
    checks=0
    def fail_after_replace(path):
        global checks
        m.check(path)
        if path==active:
            checks+=1
            if checks==2:
                raise OSError("injected post-write failure")
    reject(lambda: m.deploy(root,repo,"activate",fail_after_replace))
    assert active.read_bytes()==staged
    m.deploy(root,repo,"activate")
    assert active.read_bytes()==full
    active.write_bytes(full+b"\n# external change\n")
    reject(lambda: m.deploy(root,repo,"restore"))
    active.write_bytes(full)
    m.deploy(root,repo,"restore")
    assert active.read_bytes()==BASE and active.stat().st_mode&0o777==0o600
    assert m.deploy(root,repo,"restore")=="restore"
    png.unlink()
    png.symlink_to(active)
    reject(lambda: m.deploy(root,repo,"stage"))
    assert active.read_bytes()==BASE
print("GRUB preview fixtures passed: real syntax, native decode guard, activation, restore, tampering, rollback and symlink refusal.")
