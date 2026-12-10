#!/usr/bin/env python3
"""Dual-kernel artifact readiness fixtures; no host mutations."""
import importlib.util
from pathlib import Path
import tempfile
from types import SimpleNamespace

spec=importlib.util.spec_from_file_location("transition",Path(__file__).with_name("ghostkernel-transition.py"))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp); modules=root/"modules"; boot=root/"boot"; presets=root/"presets"
    for p in (modules,boot,presets):p.mkdir()
    def mock(*args):
        if args[0].endswith("pacman"):return SimpleNamespace(returncode=0,stdout=args[-1]+" 1.0\n")
        return SimpleNamespace(returncode=0,stdout="==> Kernel: "+Path(args[-1]).name.removeprefix("initramfs-").removesuffix(".img")+"-test\n")
    m.run=mock
    for base in m.BASES:
        release=base+"-test"; d=modules/release;d.mkdir()
        (d/"pkgbase").write_text(base+"\n");(d/"vmlinuz").write_bytes(base.encode())
        (boot/("vmlinuz-"+base)).write_bytes(base.encode())
        (boot/("initramfs-"+base+".img")).write_bytes(b"fixture")
        preset='ALL_kver="/boot/vmlinuz-'+base+'"\nPRESETS=(default)\ndefault_image="/boot/initramfs-'+base+'.img"\n'
        (presets/(base+".preset")).write_text(preset)
        assert m.kernel_state(base,modules,boot,presets)["artifact_checks_pass"]
    assert not m.kernel_state("linux-ghostos",modules,boot,presets)["fallback_initramfs"]=="MATCH"
    target=boot/"vmlinuz-linux-ghostos"
    target.write_bytes(b"wrong")
    assert not m.kernel_state("linux-ghostos",modules,boot,presets)["artifact_checks_pass"]
    target.unlink();target.symlink_to(boot/"vmlinuz-linux")
    assert not m.kernel_state("linux-ghostos",modules,boot,presets)["artifact_checks_pass"]
    target.unlink();target.write_bytes(b"linux-ghostos")
    extra=modules/"another";extra.mkdir();(extra/"pkgbase").write_text("linux-ghostos")
    assert not m.kernel_state("linux-ghostos",modules,boot,presets)["artifact_checks_pass"]
    assert m.preset_state("PRESETS=($(echo default))","linux-ghostos")=="REVIEW"
    assert m.preset_state(None,"linux-ghostos")=="UNKNOWN"
print("Dual-kernel readiness fixtures passed: separate artifacts, mismatches, symlinks, ambiguous releases and unsafe presets.")
