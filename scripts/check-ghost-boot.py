#!/usr/bin/env python3
"""Read-only boot audit and recovery lab regression fixtures."""
from pathlib import Path
import tempfile
import subprocess
root=Path(__file__).resolve().parents[1]
body=(root/"tools/ghost-boot").read_text().split("<<'PYTHON'\n",1)[1].rsplit("\nPYTHON\n",1)[0]
m={"__name__":"fixture"}
exec(compile(body,"ghost-boot","exec"),m)
with tempfile.TemporaryDirectory() as temp:
    base=Path(temp)
    a=base/"kernel"; b=base/"module"
    assert m["artifact"](a)["status"]=="MISSING"
    a.write_bytes(b"kernel"); b.write_bytes(b"kernel")
    assert m["kernel_match"](a,b)=="MATCH"
    b.write_bytes(b"different")
    assert m["kernel_match"](a,b)=="REVIEW"
    b.unlink(); b.symlink_to(a)
    assert m["artifact"](b)["status"]=="REVIEW"
    assert m["kernel_match"](a,b)=="UNKNOWN"
    preset=base/"linux.preset"
    for content,expected in (
        ("PRESETS=('default')\n#PRESETS=('default' 'fallback')\n","NOT DECLARED"),
        ("PRESETS=('default' 'fallback')\n","DECLARED"),
        ('PRESETS=("default" "fallback")\n',"DECLARED"),
        ("PRESETS=(default fallback)\n","DECLARED"),
        ('PRESETS=("$variable")\n',"UNKNOWN"),
        ("PRESETS=('default')\nPRESETS=('fallback')\n","UNKNOWN"),
    ):
        preset.write_text(content)
        assert m["fallback_preset"](preset)==expected
    m["command"]=lambda *args: {"exit":0,"output":"==> Kernel: test-kernel","error":""}
    assert m["inspect_image"](a,"test-kernel")["inspection"]=="MATCH"
    assert m["inspect_image"](a,"other-kernel")["inspection"]=="REVIEW"
    m["command"]=lambda *args: {"exit":1,"output":"","error":"fixture"}
    assert "UNKNOWN" in m["inspect_image"](a,"test-kernel")["inspection"]
    assert subprocess.run(["bash",str(root/"tools/ghost-boot"),"repair"],capture_output=True).returncode==2
    assert subprocess.run(["bash",str(root/"scripts/ghostboot-lab.sh"),"install"],capture_output=True).returncode==2
    subprocess.run(["bash","-n",str(root/"scripts/ghostboot-lab.sh")],check=True)
print("GhostBoot fixtures passed: kernel match, preset parsing, missing and unsafe artifacts, failed inspection, no install command.")
