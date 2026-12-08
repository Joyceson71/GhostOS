#!/usr/bin/env python3
"""Check narrow boot changes and rollback using a fake GRUB syntax checker."""
import importlib.util
from pathlib import Path
import signal
import tempfile
root=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("fastboot",root/"scripts/ghost-fastboot.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
defaults="GRUB_TIMEOUT=8\nGRUB_TIMEOUT_STYLE=menu\nGRUB_CMDLINE_LINUX=quiet\n"
assert m.shorten(defaults)==defaults.replace("=8","=3",1)
for bad in ("GRUB_TIMEOUT=0\n","GRUB_TIMEOUT=8\nGRUB_TIMEOUT=8\n",defaults.replace("menu","hidden")):
    try: m.shorten(bad)
    except ValueError: pass
    else: raise AssertionError("Unexpected accepted configuration")
original="""### BEGIN /etc/grub.d/00_header ###
if [ x$feature_timeout_style = xy ] ; then
  set timeout_style=menu
  set timeout=8
# Fallback normal timeout code in case the timeout_style feature is
# unavailable.
else
  set timeout=8
fi
### END /etc/grub.d/00_header ###
menuentry 'GhostOS' {
 linux /boot/vmlinuz-linux root=UUID=test rw quiet
 initrd /boot/initramfs-linux.img
}
menuentry 'Memory test' {
 linux16 /boot/memtest86+/memtest.bin
}
menuentry 'Recovery' {
 linux /boot/vmlinuz-linux root=UUID=test rw systemd.unit=multi-user.target
 initrd /boot/initramfs-linux.img
}
"""
expected=original.replace("set timeout=8","set timeout=3")
assert m.shorten_config(original)==expected
assert m.shorten_config(expected)==expected
for malformed in (original.replace("set timeout_style=menu","set timeout_style=hidden"),
                  original.replace("### BEGIN /etc/grub.d/00_header ###",""),
                  original.replace("  set timeout=8","  set timeout=7",1),
                  original.replace("else\n  set timeout=8","else\n  set timeout=3")):
    try:m.shorten_config(malformed)
    except ValueError:pass
    else:raise AssertionError("Custom or malformed timeout accepted")
for changed in (expected.replace("root=UUID=test","root=UUID=wrong"),
                expected.replace("menuentry 'Memory test'","menuentry 'Other'"),
                expected+"# unrelated change\n"):
    try:m.validate_candidate(original,changed)
    except ValueError:pass
    else:raise AssertionError("Unrelated configuration change accepted")
for case in ("success","candidate-check-failure","changed-entry","final-check-failure","idempotent"):
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp);d=base/"etc/default/grub";g=base/"boot/grub/grub.cfg"
        for p in (d.parent,g.parent,base/"var/backups"):p.mkdir(parents=True)
        d.write_text(defaults);g.write_text(original);g.chmod(0o600)
        if case=="idempotent":d.write_text(m.shorten(defaults));g.write_text(expected)
        def fake(*args):
            assert args[0].endswith("grub-script-check"),"Must not regenerate GRUB"
            path=Path(args[-1])
            if path!=g:
                assert d.read_text()==defaults
                assert g.read_text()==original
                assert path.read_text()==expected
                if case=="candidate-check-failure":raise OSError("fixture")
                if case=="changed-entry":path.write_text(expected.replace("root=UUID=test","root=UUID=wrong"))
            elif case=="final-check-failure" and "timeout=3" in g.read_text():
                raise OSError("final syntax check fixture")
        handlers={sig:signal.getsignal(sig) for sig in (signal.SIGINT,signal.SIGTERM)}
        try:
            backup=m.deploy(base,fake)
            assert case in ("success","idempotent")
            assert g.read_text()==expected and d.read_text()==m.shorten(defaults)
            if case=="success":assert backup.joinpath("grub.cfg").read_text()==original
            else:assert backup is None
        except (OSError,ValueError):
            assert case not in ("success","idempotent")
            assert g.read_text()==original and d.read_text()==defaults
        finally:
            for sig,handler in handlers.items():signal.signal(sig,handler)
        assert g.stat().st_mode&0o777==0o600
print("Fastboot fixtures passed: exact timeout-only edit, preserved entries, backup, idempotence and three failure rollbacks.")
