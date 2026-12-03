#!/usr/bin/env python3
"""Check narrow boot changes and rollback using a fake GRUB generator."""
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
original="""set timeout=8
set timeout_style=menu
menuentry 'GhostOS' {
 linux /boot/vmlinuz-linux root=UUID=test rw quiet
 initrd /boot/initramfs-linux.img
}
menuentry 'Recovery' {
 linux /boot/vmlinuz-linux root=UUID=test rw systemd.unit=multi-user.target
 initrd /boot/initramfs-linux.img
}
"""
for case in ("success","generator-failure","changed-entry","final-check-failure"):
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp);d=base/"etc/default/grub";g=base/"boot/grub/grub.cfg"
        for p in (d.parent,g.parent,base/"var/backups"):p.mkdir(parents=True)
        d.write_text(defaults);g.write_text(original);g.chmod(0o600)
        def fake(*args):
            if args[0].endswith("grub-mkconfig"):
                assert d.read_text()==defaults.replace("=8","=3",1)
                if case=="generator-failure":raise OSError("fixture")
                new=original.replace("timeout=8","timeout=3")
                if case=="changed-entry":new=new.replace("root=UUID=test","root=UUID=wrong")
                Path(args[-1]).write_text(new)
            elif case=="final-check-failure" and args[-1]==str(g) and "timeout=3" in g.read_text():
                raise OSError("final syntax check fixture")
        handlers={sig:signal.getsignal(sig) for sig in (signal.SIGINT,signal.SIGTERM)}
        try:
            backup=m.deploy(base,fake)
            assert case=="success"
            assert "timeout=3" in g.read_text()
            assert backup.joinpath("grub.cfg").read_text()==original
        except (OSError,ValueError):
            assert case!="success"
            assert g.read_text()==original and d.read_text()==defaults
        finally:
            for sig,handler in handlers.items():signal.signal(sig,handler)
        assert g.stat().st_mode&0o777==0o600
print("Fastboot fixtures passed: timeout, preserved entries, backup and three failure rollbacks.")
