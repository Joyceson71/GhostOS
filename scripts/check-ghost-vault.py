#!/usr/bin/env python3
"""Exercise real GnuPG using disposable data and a public fixture password."""
from pathlib import Path
import json
import os
import runpy
import tempfile
root=Path(__file__).resolve().parents[1]
m=runpy.run_path(str(root/"tools/ghost-vault"))
error=m["VaultError"]
def reject(fn,*args):
    try:fn(*args)
    except error:pass
    else:raise AssertionError("Expected rejection")
with tempfile.TemporaryDirectory() as t:
    base=Path(t);vault=base/"vault"
    plain=base/"source.txt";data=b"Disposable GhostVault fixture\n"+bytes(range(256))*16
    plain.write_bytes(data)
    password="disposable fixture password only"
    encrypted=m["encrypt_file"](vault,plain,"example",password)
    assert encrypted.name=="example.gpg"
    assert encrypted.stat().st_mode&0o777==0o600
    assert vault.stat().st_mode&0o777==0o700
    assert data not in encrypted.read_bytes() and plain.read_bytes()==data
    assert m["entries"](vault)==[("example.gpg",encrypted.stat().st_size)]
    dest=base/"export.txt"
    m["export_file"](vault,encrypted.name,dest,password)
    assert dest.read_bytes()==data and dest.stat().st_mode&0o777==0o600
    before=encrypted.read_bytes()
    reject(m["encrypt_file"],vault,plain,"example",password)
    assert encrypted.read_bytes()==before
    reject(m["export_file"],vault,encrypted.name,dest,password)
    assert dest.read_bytes()==data
    wrong=base/"wrong.txt"
    reject(m["export_file"],vault,encrypted.name,wrong,"wrong fixture password")
    assert not wrong.exists()
    broken=vault/"broken.gpg";broken.write_bytes(before[:-10]);broken.chmod(0o600)
    reject(m["export_file"],vault,broken.name,wrong,password)
    assert not wrong.exists()
    assert not list(base.glob(".ghostvault-*")) and not list(vault.glob(".ghostvault-*"))
    reject(m["encrypt_file"],vault,plain,"../outside",password)
    reject(m["encrypt_file"],vault,plain,"short","short")
    reject(m["encrypt_file"],vault,plain,"newline","password\ninjection")
    link=base/"link.txt";link.symlink_to(plain)
    reject(m["encrypt_file"],vault,link,"link",password)
    reject(m["export_file"],vault,encrypted.name,vault/"plaintext",password)
    insecure=base/"insecure";insecure.mkdir(mode=0o755)
    reject(m["private_dir"],insecure)
    alias=base/"alias";alias.symlink_to(vault,target_is_directory=True)
    reject(m["private_dir"],alias)
    assert plain.read_bytes()==data
assert 'bindcmd("CTRL + ALT + V", "ghost-vault")' in (root/"config/hypr/hyprland.lua").read_text()
assert '("ghost-vault",)' in (root/"tools/ghost-command").read_text()
assert "gnupg" in (root/"iso/ghostos/packages.x86_64").read_text().splitlines()
print("GhostVault: real encryption/export, wrong password, tampering, no overwrite, private modes, symlinks and original preservation passed.")
