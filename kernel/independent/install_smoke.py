#!/usr/bin/env python3
"""Verify image-only install, staged update and rollback, no physical devices."""
import os, shutil, tempfile
from pathlib import Path
import native_install as n
from system_smoke import guest
def reject(fn):
    try:fn()
    except (ValueError,FileExistsError):return
    raise AssertionError("unexpected success")
def test(image,kernel,graphics):
    baseline=n.digest(image)
    with tempfile.TemporaryDirectory(prefix="ghost-install-test-") as d:
        root=Path(d);installed=root/"installed.raw";staged=root/"staged.raw";rollback=root/"rollback.raw"
        n.publish_copy(image,installed,baseline)
        assert n.digest(installed)==baseline
        reject(lambda:n.publish_copy(image,installed,baseline))
        reject(lambda:n.publish_copy(image,root/"bad.raw","0"*64))
        assert not (root/"bad.raw").exists()
        guest(installed,[(b"write /tmp/version old",b"\r\nok\r\n"),(b"sync",b"saved generation 1")],b"GhostOS native NVMe root selected")
        checkpoint=n.digest(installed);root_state=n.verify(installed)
        n.stage(installed,staged,checkpoint,kernel,graphics)
        assert n.verify(staged)==root_state and n.digest(installed)==checkpoint
        guest(staged,[(b"cat /tmp/version",b"old\r\n"),(b"rm /tmp/version",b"\r\nok\r\n"),(b"write /tmp/version new",b"\r\nok\r\n"),(b"sync",b"saved generation 2")],b"GhostFS snapshot restored")
        assert n.digest(installed)==checkpoint
        n.publish_copy(installed,rollback,checkpoint)
        guest(rollback,[(b"cat /tmp/version",b"old\r\n"),(b"disk",b"GhostFS generation: 1 rw")],b"GhostFS snapshot restored")
        assert n.digest(rollback)==checkpoint
        bad=root/"invalid.raw";shutil.copyfile(installed,bad)
        with bad.open("r+b") as f:f.seek(-512+16,2);b=f.read(1);f.seek(-1,1);f.write(bytes([b[0]^1]))
        reject(lambda:n.stage(bad,root/"bad-stage.raw",n.digest(bad),kernel,graphics))
        assert not (root/"bad-stage.raw").exists()
        assert n.digest(image)==baseline
        print("Install, SHA verification, no overwrite, root-preserving update, cold boot, full-image rollback and damaged GPT rejection PASS",flush=True)
if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("image",type=Path);p.add_argument("kernel",type=Path);p.add_argument("graphics",type=Path);a=p.parse_args()
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    test(a.image.resolve(strict=True),a.kernel.resolve(strict=True),a.graphics.resolve(strict=True))

