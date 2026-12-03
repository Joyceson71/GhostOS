#!/usr/bin/env python3
from pathlib import Path
import importlib.util
import tempfile
import signal
import os
root=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("brand",root/"scripts/install-ghost-brand.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
with tempfile.TemporaryDirectory() as t:
    target=Path(t)
    p=target/"usr/share/pixmaps/ghostos.svg"
    p.parent.mkdir(parents=True)
    p.write_bytes(b"old logo")
    def fail(path,data,mode,gid):
        if path.name=="logo.txt":
            raise OSError("injected failure")
        m.write_file(path,data,mode,gid)
    try:
        m.deploy(target,root,fail)
    except OSError:
        pass
    else:
        raise AssertionError("Expected injected error")
    assert p.read_bytes()==b"old logo"
    assert not (target/"usr/share/ghostos/branding/logo.txt").exists()
    previous=signal.signal(signal.SIGTERM,m.interrupted)
    def interrupt(path,data,mode,gid):
        m.write_file(path,data,mode,gid)
        if path.name=="logo.txt":
            os.kill(os.getpid(),signal.SIGTERM)
    try:
        m.deploy(target,root,interrupt)
    except InterruptedError:
        pass
    else:
        raise AssertionError("Expected signal interruption")
    finally:
        signal.signal(signal.SIGTERM,previous)
    assert p.read_bytes()==b"old logo"
    assert not (target/"usr/share/ghostos/branding/logo.txt").exists()
    backup=m.deploy(target,root)
    assert (backup/"usr/share/pixmaps/ghostos.svg").read_bytes()==b"old logo"
    for name,src in m.files(root).items():
        assert (target/name).read_bytes()==src.read_bytes()
    p.unlink()
    p.symlink_to(target/"var/backups")
    try:
        m.deploy(target,root)
    except ValueError:
        pass
    else:
        raise AssertionError("Symlink accepted")
print("Brand installation fixtures passed: byte checks, backup, rollback and symlink refusal.")
