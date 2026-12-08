#!/usr/bin/env python3
"""Test privacy, unavailable data, journal limits, and exclusive report output."""
import json
from pathlib import Path
import runpy
import tempfile
import stat

root=Path(__file__).resolve().parents[1]
m=runpy.run_path(str(root/"tools/ghost-report"))
summarize=m["journal_summary"]
secret="example-secret-token /home/private-user 192.0.2.1"
rows=[{"MESSAGE":"SMBus Timeout! "+secret},{"MESSAGE":"amdgpu error "+secret}]
assert summarize(None)["visible_count"] is None
assert summarize("not json")["status"]=="unavailable"
assert summarize("")["visible_count"]==0
summary=summarize("\n".join(map(json.dumps,rows)),kernel=True)
assert summary["categories"]=={"i2c_smbus":1,"graphics":1}
assert secret not in json.dumps(summary)
assert summarize("\n".join(json.dumps({}) for _ in range(201)))=={"status":"capped","visible_count":200}
def fake(args):
    if args[0]=="systemd-analyze":return "Startup finished in 3.162s (firmware) + 6.171s (loader) + 5.849s (kernel) + 2.790s (userspace) = 17.972s"
    if args[0]=="journalctl":return "\n".join(map(json.dumps,rows))
    if "--failed" in args:return "private-service.service loaded failed failed "+secret+"\n"
    return "active\n"
report=m["collect"](fake)
assert report["boot_seconds"]["total"]==17.972
assert report["failed_services"]=={"system":1,"user":1}
assert report["storage"]["trim_timer"]=="active"
assert secret not in json.dumps(report)
assert "private-service" not in json.dumps(report)
with tempfile.TemporaryDirectory() as t:
    directory=Path(t)/"reports"
    first=m["save"](report,directory)
    second=m["save"](report,directory)
    assert first!=second and json.loads(first.read_text())==report
    assert stat.S_IMODE(first.stat().st_mode)==0o600
    directory.chmod(0o755)
    try:m["save"](report,directory)
    except ValueError:pass
    else:raise AssertionError("Shared report directory accepted")
    link=Path(t)/"link";link.symlink_to(directory,target_is_directory=True)
    try:m["save"](report,link)
    except ValueError:pass
    else:raise AssertionError("Symlink accepted")
print("Diagnostic summary privacy, bounded journals, missing data and private file fixtures passed.")
