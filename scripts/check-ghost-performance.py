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
