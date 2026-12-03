#!/usr/bin/env python3
"""Check the staged desktop payload and non-destructive migration audit."""
import importlib.util
from pathlib import Path
import tempfile
import subprocess

root=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("desktop_package",root/"scripts/desktop-package.py")
mod=importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
with tempfile.TemporaryDirectory() as temp:
    target=Path(temp)/"payload"
    mod.stage(root,target)
    files=mod.inventory(root)
    assert {p.relative_to(target) for p in target.rglob("*") if p.is_file()}==set(files)
    for dest,(source,mode) in files.items():
        assert (target/dest).read_bytes()==source.read_bytes()
        assert (target/dest).stat().st_mode & 0o777==mode
        assert str(dest).startswith(("usr/bin/","usr/share/ghostos/desktop-defaults/"))
    assert not (target/"etc").exists()
    assert not (target/"usr/local").exists()
    try:
        mod.stage(root,target)
    except ValueError:
        pass
    else:
        raise AssertionError("Existing payload was accepted")
    status=(root/"tools/ghost-desktop-status").read_text()
    for name in mod.TOOLS:
        assert name in status
    for name in mod.TOOLS:
        subprocess.run(["bash","-n",str(target/"usr/bin"/name)],check=True)
print(f"Desktop package staging verified: {len(mod.TOOLS)} tools, {len(files)-len(mod.TOOLS)} profile files; no user configuration writes.")
