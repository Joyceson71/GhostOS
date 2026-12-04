#!/usr/bin/env python3
"""Test isolated GRUB installer with real syntax checks."""
import importlib.util
from pathlib import Path
import tempfile
repo=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("theme",repo/"scripts/ghost-grub-theme.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
BASE=b"""set default=0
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
    try: call()
    except (ValueError,OSError): return
    raise AssertionError("Expected refusal")
with tempfile.TemporaryDirectory() as td:
    root=Path(td)
    grub=root/"boot/grub"
    grub.mkdir(parents=True)
    cfg=grub/"grub.cfg"
    cfg.write_bytes(BASE)
    staged,trial,full=m.variants(BASE)
    assert staged.startswith(BASE) and trial.startswith(BASE) and full.startswith(BASE)
    assert b"terminal_output gfxterm" not in staged
    reject(lambda:m.variants(BASE.replace(b"terminal_output console",b"terminal_output gfxterm")))
    m.deploy(root,repo,"stage")
    assert cfg.read_bytes()==staged
    assert (grub/"ghostos-text.cfg").read_bytes()==BASE
    assert (grub/"ghostos-visitor.cfg").read_bytes()==trial
    png=grub/"ghostos-visitor/background.png"
    data=png.read_bytes()
    png.write_bytes(b"bad")
    reject(lambda:m.deploy(root,repo,"activate"))
    assert cfg.read_bytes()==staged
    png.write_bytes(data)
    checks=0
    def fail_after(path):
        global checks
        m.check(path)
        if path==cfg:
            checks+=1
            if checks==2: raise OSError("injected post-write failure")
    reject(lambda:m.deploy(root,repo,"activate",fail_after))
    assert cfg.read_bytes()==staged
    m.deploy(root,repo,"activate")
    assert cfg.read_bytes()==full
    cfg.write_bytes(full+b"\n# external change\n")
    reject(lambda:m.deploy(root,repo,"restore"))
    cfg.write_bytes(full)
    m.deploy(root,repo,"restore")
    assert cfg.read_bytes()==BASE
print("GRUB trial, promotion, tamper refusal, rollback and recovery passed.")
