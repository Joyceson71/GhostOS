from pathlib import Path
import runpy
root=Path(__file__).resolve().parents[1]
m=runpy.run_path(str(root/"tools/ghost-performance"))
assert m["meminfo"]("MemTotal: 8192 kB\nMemAvailable: 4096 kB\nSwapTotal: 1024 kB\nSwapFree: 512 kB\n")=={"total_mib":8.0,"used_mib":4.0,"available_mib":4.0,"swap_mib":1.0,"swap_used_mib":0.5}
assert m["meminfo"]("")["used_mib"] is None
assert m["pressure"]("some avg10=1.25 avg60=0.00\nfull avg10=0.01")=={"some":1.25,"full":0.01}
a=m["cpu"]("cpu 1 2 3 4 5 6 7 8 90 100\n")
assert a==(36,9)
assert m["utilization"]((100,50),(200,125))==25
assert m["utilization"]((100,50),(100,50)) is None
assert m["utilization"](None,(100,50)) is None
s=(root/"config/quickshell/ghostos/shell.qml").read_text()
assert s.count("watchChanges: true; preload: true")==3
assert 'readonly property bool motionEnabled: motionPreference === "on" || (motionPreference !== "off" && !lightweight)' in s
assert 'function motionState(): string' in s
assert 'duration: shell.motionDuration(210)' in s
print("Performance report and shared motion policy fixtures passed.")

from unittest.mock import patch
rows=[{"cpu_busy_percent":2.0,"used_mib":500},{"cpu_busy_percent":6.0,"used_mib":700},{"cpu_busy_percent":3.0,"used_mib":600}]
summary=m["summarize"](rows)
assert summary["cpu_busy_percent"]=={"median":3.0,"min":2.0,"max":6.0}
assert summary["used_mib"]["median"]==600
assert summary["available_mib"] is None
for count,interval in ((1,1),(61,1),(5,0),(60,5)):
    try:m["benchmark"](count,interval)
    except ValueError:pass
    else:raise AssertionError("Unbounded benchmark accepted")
import tempfile
with tempfile.TemporaryDirectory() as t:
    proc=Path(t)
    (proc/"stat").write_text("cpu 1 2 3 4 5 6 7 8")
    (proc/"meminfo").write_text("MemTotal: 8192 kB\nMemAvailable: 4096 kB\n")
    (proc/"pressure").mkdir()
    (proc/"pressure/memory").write_text("some avg10=0.00\nfull avg10=0.00\n")
    with patch("time.sleep"):
        data=m["benchmark"](3,1,proc,"fixture")
    assert len(data["samples"])==3 and data["summary"]["used_mib"]["median"]==4
    assert data["summary"]["memory_full_avg10"]["max"]==0
print("Bounded benchmark statistics and unavailable-metric fixtures passed.")
