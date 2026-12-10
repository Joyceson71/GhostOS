#!/usr/bin/env python3
import importlib.util
from pathlib import Path
import shutil
import subprocess
import tempfile
spec=importlib.util.spec_from_file_location("preview",Path(__file__).with_name("ghostos-channel-preview.py"))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
valid="https://updates.example.invalid/ghostos"
assert m.render(valid+"/")==m.render(valid)
for url in ("http://updates.example.invalid","https://user@updates.example.invalid","https://updates.example.invalid/?q=1","https://updates.example.invalid/#x","https://updates.example.invalid/../x","https://updates.example.invalid/%0a","https://updates.example.invalid\nSigLevel = Never","https://localhost","https://127.0.0.1","https://updates.example.invalid:444","https://-bad.example.invalid"):
    try:m.render(url)
    except ValueError:pass
    else:raise AssertionError("Unsafe URL accepted")
if shutil.which("pacman-conf"):
    with tempfile.TemporaryDirectory() as tmp:
        config=Path(tmp)/"pacman.conf"
        config.write_text("[options]\nArchitecture = x86_64\nSigLevel = Required DatabaseOptional\n"+m.render(valid))
        def query(key):
            return subprocess.check_output(["pacman-conf","--config",str(config),"--repo","ghostos",key],text=True).split()
        assert set(query("SigLevel"))=={"PackageRequired","PackageTrustedOnly","DatabaseRequired","DatabaseTrustedOnly"}
        assert query("Server")==[valid+"/x86_64"]
    print("Native pacman-conf parsed strict channel signature policy and architecture URL.")
else:print("Native pacman-conf unavailable; URL and stanza fixtures only.")
print("Channel preview fixtures passed; no repository enrolled.")
