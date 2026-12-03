#!/usr/bin/env python3
"""Exercise GhostFS using private scratch directories and fake storage data."""
import os
from pathlib import Path
import tempfile
import subprocess

root=Path(__file__).resolve().parents[1]
source=(root/"tools/ghost-fs").read_text().split("<<'PYTHON'\n",1)[1].rsplit("\nPYTHON\n",1)[0]
m={"__name__":"fixture"}
exec(compile(source,"ghost-fs","exec"),m)
def reject(fn,*args):
    try:
        fn(*args)
    except (ValueError,OSError):
        return
    raise AssertionError("Expected rejection")
with tempfile.TemporaryDirectory() as temp:
    base=Path(temp)
    dev=base/"sys/fs/ext4/nvme0n1p2"
    dev.mkdir(parents=True)
    (dev/"errors_count").write_text("3\n")
    assert m["ext4_counters"](base/"sys")=={"nvme0n1p2":3}
    (dev/"errors_count").write_text("invalid")
    assert m["ext4_counters"](base/"sys")=={"nvme0n1p2":None}
    report={"schema":1,"root":{"filesystems":[{"source":"/dev/test","fstype":"ext4"}]},
            "block_devices":{"blockdevices":[]},"usage":{"/":{"used_percent":95,"inode_percent":92}},
            "ext4_errors":{"test":3},"trim_enabled":{"output":"disabled"}}
    notes=m["warnings"](report)
    assert len(notes)==4 and any("ext4 errors" in n for n in notes)
    calls=[]
    def command(*args):
        calls.append(args)
        return {"exit":0,"output":"fixture-package 1.0" if args[-1]=="-Q" else "fixture-package","error":""}
    m["command"]=command
    old=os.umask(0o077)
    try:
        directory=m["create_inventory"](base,report)
        assert calls==[("pacman","-Q"),("pacman","-Qqe")]
        m["verify_inventory"](directory)
        (directory/"packages.txt").write_text("tampered")
        reject(m["verify_inventory"],directory)
        (directory/"packages.txt").unlink()
        (directory/"packages.txt").symlink_to(directory/"explicit-packages.txt")
        reject(m["verify_inventory"],directory)
        alias=base/"alias"
        alias.symlink_to(directory,target_is_directory=True)
        reject(m["verify_inventory"],alias)
        bad=base/"bad"
        bad.mkdir(mode=0o755); bad.chmod(0o755)
        reject(m["create_inventory"],bad,report)
        reject(m["create_inventory"],base,dict(report,root={"unavailable":"fixture"}))
        assert subprocess.run(["bash",str(root/"tools/ghost-fs"),"repair"],capture_output=True).returncode==2
    finally:
        os.umask(old)
print("GhostFS fixtures passed: capacity warnings, ext4 counters, inventory integrity, unsafe paths and read-only operation.")
