#!/usr/bin/env python3
"""Check the staged desktop payload and non-destructive migration audit."""
import ast
import importlib.util
import re
import shlex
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
        assert str(dest).startswith(("usr/bin/","usr/lib/ghostos/luna_core/","usr/lib/systemd/user/","usr/share/ghostos/desktop-defaults/","usr/share/icons/GhostOS-Apparition/","usr/share/applications/ghostos-profiles.desktop","usr/share/applications/ghostos-control.desktop"))
    assert (target/"usr/share/applications/ghostos-profiles.desktop").read_bytes()==(root/"installer/desktop/ghostos-profiles.desktop").read_bytes()
    assert len(list((target / "usr/share/ghostos/desktop-defaults/branding/wallpapers/concepts").glob("*.png"))) == 6
    assert {"luna-theme", "luna-wallpaper", "luna-rhythm"} <= set(mod.TOOLS)
    for name in ("luna-lunar-cycle.service","luna-lunar-cycle.timer"):
        assert (target/"usr/lib/systemd/user"/name).read_bytes()==(root/"installer/systemd/user"/name).read_bytes()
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
        path=target/"usr/bin"/name
        if re.match(r"^#!.*python3(?:\s|$)",path.read_text().splitlines()[0]):
            ast.parse(path.read_text(),filename=str(path))
        else:
            subprocess.run(["bash","-n",str(path)],check=True)
    import configparser
    for name in ("ghostos-luna.service","ghostos-luna-wake.service","ghostos-luna-ui.service"):
        unit=root/"installer/systemd/user"/name
        cfg=configparser.ConfigParser(interpolation=None);cfg.read(unit)
        service=cfg["Service"]
        assert service["NoNewPrivileges"]=="true" and service["UMask"]=="0077"
        assert service["LockPersonality"]=="true"
        if name!="ghostos-luna-ui.service":
            assert service["RestrictRealtime"]=="true"
            assert "RestrictSUIDSGID" not in service
            assert service["RuntimeDirectoryMode"]=="0700"
        assert "PrivateNetwork" not in service and "RestrictNamespaces" not in service
        assert (target/"usr/lib/systemd/user"/name).read_bytes()==unit.read_bytes()
    # Explicit coverage rather than comparing an incomplete inventory to itself.
    native={"ghost-session-guard","ghost-sidebar","ghost-eye","ghost-shield","ghost-command","ghost-vault","ghost-profiles",
            "ghost-trace","ghost-void","ghost-restore","ghost-performance"}
    assert native <= set(mod.TOOLS)
    migration=(root/"tools/ghost-desktop-migrate").read_text()
    tree=ast.parse(migration.split("<<'PYTHON'\n",1)[1].rsplit("\nPYTHON\n",1)[0])
    migratable=next(ast.literal_eval(node.value) for node in tree.body
        if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="TOOLS" for t in node.targets))
    assert native <= set(migratable) <= set(mod.TOOLS)
    recipe=(root/"pkgbuilds/ghostos-desktop/PKGBUILD").read_text()
    deps=set(shlex.split(re.search(r"^depends=\(([^\n]*)\)$",recipe,re.M)[1]))
    assert {"gtk3","gtk-layer-shell","python-gobject","python-cairo","gnupg","iproute2","ghostctl>=0.6.0",
            "cliphist","wl-clipboard","grim","slurp","xdg-user-dirs","brightnessctl","btop"} <= deps
    for name in native:
        assert (root/"iso/ghostos/airootfs/usr/local/bin"/name).read_bytes()==(target/"usr/bin"/name).read_bytes()
print(f"Desktop package staging verified: {len(mod.TOOLS)} tools, {len(files)-len(mod.TOOLS)} profile files; no user configuration writes.")
