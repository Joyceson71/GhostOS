#!/usr/bin/env python3
"""Exercise migration success and rollback against an unprivileged fixture."""
import os
from pathlib import Path
import re
import subprocess
import tempfile

repo = Path(__file__).resolve().parents[1]
source = (repo / "scripts/migrate-installed-obsidian.sh").read_text()

def run_case(failure):
    with tempfile.TemporaryDirectory(prefix="ghostos-migration-") as tmp:
        base = Path(tmp)
        system = base / "system"
        fake_repo = base / "repo"
        (fake_repo / "scripts").mkdir(parents=True)
        for name in ("iso", "branding"):
            (fake_repo / name).symlink_to(repo / name, target_is_directory=True)
        # Redirect only literal system paths, not repository-relative source paths.
        script = re.sub(r"(?<![a-zA-Z0-9_])/(?=etc/|usr/|boot/|var/)", str(system) + "/", source)
        script = script.replace("[[ $EUID == 0 ]]", "[[ $EUID == $(id -u) ]]")
        script = script.replace(')" == 0 ]]', ')" == "$(id -u)" ]]')
        target = fake_repo / "scripts/migrate-installed-obsidian.sh"
        target.write_text(script)
        originals = {
            "etc/ghostos-install-state": "installed\n",
            "etc/default/grub": "GRUB_TIMEOUT=3\nGRUB_TIMEOUT_STYLE=hidden\nGRUB_DISABLE_BOOTNEXT=false\nGRUB_CMDLINE_LINUX=quiet\n",
            "boot/grub/grub.cfg": "original grub\n",
            "boot/vmlinuz-linux": "kernel\n",
            "usr/share/grub/themes/obsidian/theme.txt": "original theme\n",
            "usr/share/grub/themes/obsidian/background.png": "original background\n",
            "usr/local/bin/ghostos-session": "original session\n",
            "usr/local/bin/ghost-hyde-session": "original hyde\n",
            "usr/share/ghostos/hyde-profile/config": "original profile\n",
        }
        for name, contents in originals.items():
            p = system / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(contents)
        for name in ("usr/share/applications", "usr/share/wayland-sessions", "var"):
            (system / name).mkdir(parents=True, exist_ok=True)
        dangling = system / "usr/local/bin/ghost-hyde-return"
        dangling.symlink_to("missing-target")
        stubs = base / "bin"
        stubs.mkdir()
        commands = {
            "grub-mkconfig": """printf '%s\\n' 'linux /vmlinuz-linux root=fixture systemd.unit=multi-user.target' > "$2" """,
            "grub-script-check": 'test "$FAILURE" != grub',
            "sync": 'test "$FAILURE" != sync',
        }
        for name, body in commands.items():
            p = stubs / name
            p.write_text("#!/bin/bash\n" + body + "\n")
            p.chmod(0o755)
        env = dict(os.environ, PATH=str(stubs) + ":" + os.environ["PATH"], FAILURE=failure)
        result = subprocess.run(["bash", str(target)], env=env, text=True, capture_output=True)
        assert (result.returncode == 0) == (failure == ""), result.stdout + result.stderr
        backup = system / "var/backups"
        dirs = list(backup.glob("ghostos-obsidian.*"))
        assert len(dirs) == 1 and dirs[0].stat().st_mode & 0o777 == 0o700
        assert not list((system / "boot/grub").glob(".ghostos-cfg.*"))
        if failure:
            assert "restored original files" in result.stderr, result.stderr
            for name, contents in originals.items():
                assert (system / name).read_text() == contents, name
            assert not (system / "usr/share/grub/themes/obsidian/panel_c.png").exists()
            assert dangling.is_symlink() and os.readlink(dangling) == "missing-target"
            for name in ("usr/local/bin/ghost-health", "usr/local/bin/ghost-control",
                         "usr/local/bin/ghost-theme", "usr/local/bin/ghost-shell", "usr/local/bin/ghost-wallpaper", "usr/local/bin/ghost-fetch", "usr/local/bin/ghost-render-wallpaper", "usr/local/bin/ghost-palette", "usr/local/bin/ghost-wallpaper-cache",
                         "usr/share/applications/ghostos-control.desktop"):
                assert not (system / name).exists(), name
        else:
            assert "OBSIDIAN_SYSTEM_UPDATE_OK" in result.stdout
            for asset in (repo / "branding/grub/obsidian").glob("*.png"):
                assert (system / "usr/share/grub/themes/obsidian" / asset.name).read_bytes() == asset.read_bytes()
            assert "GRUB_TIMEOUT=8" in (system / "etc/default/grub").read_text()
            assert "GRUB_TIMEOUT_STYLE=menu" in (system / "etc/default/grub").read_text()
            assert "GRUB_DISABLE_BOOTNEXT=true" in (system / "etc/default/grub").read_text()
            assert "GRUB_DISABLE_BOOTNEXT=false" not in (system / "etc/default/grub").read_text()
            assert "GRUB_CMDLINE_LINUX=quiet" in (system / "etc/default/grub").read_text()
            assert (system / "usr/local/bin/ghost-control").is_file()
            assert not (system / "usr/share/ghostos/hyde-profile").exists()
            assert (dirs[0] / "retired-hyde-profile/config").read_text() == "original profile\n"
        print("Migration fixture passed:", failure or "success")

for failure in ("", "grub", "sync"):
    run_case(failure)

