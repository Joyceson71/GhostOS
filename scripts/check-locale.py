#!/usr/bin/env python3
"""Test the locale migration on fixtures, not the host system."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
helper = root / "tools/ghost-normalize-locale"
with tempfile.TemporaryDirectory() as tmp:
    file = Path(tmp) / "locale.conf"
    cases = {
        'LANG=en_IN\nLC_TIME=en_IN\nLC_CTYPE="en_IN"\nLC_NUMERIC=de_DE.UTF-8\n# LANG=en_IN\n': 'LANG=en_IN.UTF-8\nLC_TIME=en_IN.UTF-8\nLC_CTYPE="en_IN.UTF-8"\nLC_NUMERIC=de_DE.UTF-8\n# LANG=en_IN\n',
        'LANG=C.UTF-8\nLC_TIME=en_US.UTF-8\n': 'LANG=C.UTF-8\nLC_TIME=en_US.UTF-8\n',
        'LANG=en_IN.UTF-8\nLC_TIME=en_IN.utf8\n': 'LANG=en_IN.UTF-8\nLC_TIME=en_IN.utf8\n',
    }
    for old, new in cases.items():
        file.write_text(old)
        file.chmod(0o644)
        for _ in range(2):
            subprocess.run([str(helper), str(file)], check=True)
            assert file.read_text() == new
            assert file.stat().st_mode & 0o777 == 0o644
    symlink = Path(tmp) / "link"
    symlink.symlink_to(file)
    assert subprocess.run([str(helper), str(symlink)]).returncode != 0
assert helper.read_bytes() == (root/"iso/ghostos/airootfs/usr/local/lib/ghostos/normalize-locale").read_bytes()
assert "/usr/local/lib/ghostos/normalize-locale /etc/locale.conf" in (root/"tools/ghost-install-finalize").read_text()
print("Locale correction fixtures passed; other regional settings preserved.")
