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

assert m["delivered"]((100,50),(200,75),96)==24
assert m["delivered"]((100,50),(90,75),96) is None
assert m["delivered"]((100,50),(100,75),96) is None
assert m["delivered"]((100,50),(200,40),96) is None
assert m["delivered"](None,(200,75),96) is None
assert m["safe_temperature"]([{"sensor":"k10temp","celsius":42}])
assert not m["safe_temperature"]([{"sensor":"k10temp","celsius":80}])
assert not m["safe_temperature"]([{"sensor":"nvme","celsius":30}])
for seconds in (0,1,9,100):
    try:m["cpu_probe"](seconds)
    except ValueError:pass
    else:raise AssertionError("Unbounded CPU probe")
with tempfile.TemporaryDirectory() as t:
    sys=Path(t)
    policy=sys/"devices/system/cpu/cpufreq/policy0";policy.mkdir(parents=True)
    (policy/"scaling_cur_freq").write_text("399000")
    (policy/"cpuinfo_avg_freq").write_text("399000")
    (policy/"scaling_min_freq").write_text("1100000")
    (policy/"scaling_driver").write_text("amd-pstate-epp")
    sensor=sys/"class/hwmon/hwmon0";sensor.mkdir(parents=True)
    (sensor/"name").write_text("k10temp")
    (sensor/"temp1_input").write_text("42000")
    mains=sys/"class/power_supply/ADP1";mains.mkdir(parents=True)
    (mains/"type").write_text("Mains")
    (mains/"online").write_text("1")
    snapshot=m["policy_snapshot"](sys)
    assert snapshot["policies"][0]["average_mhz"]==399
    assert snapshot["policies"][0]["policy_min_mhz"]==1100
    assert snapshot["policies"][0]["hardware_max_mhz"] is None
    assert snapshot["power_supplies"][0]["online"]==1
    assert m["safe_temperature"](snapshot["temperatures"])
    (sensor/"temp1_input").write_text("81000")
    assert not m["safe_temperature"](m["temperatures"](sys))
print("Power audit, CPPC arithmetic and load refusal fixtures passed.")

baseline={"schema":2,"cpu":0,"requested_seconds":5,"stopped":None,"workload":{"iterations_per_second":1000},"driver":"amd-pstate-epp","median_average_mhz":399}
candidate={**baseline,"driver":"amd-pstate","workload":{"iterations_per_second":3000},"median_average_mhz":1200}
comparison=m["compare_probes"](baseline,candidate)
assert comparison["throughput_ratio"]==3 and comparison["throughput_change_percent"]==200
for bad in ({**candidate,"cpu":1},{**candidate,"requested_seconds":3},{**candidate,"stopped":"temperature"},{**candidate,"schema":1},{**candidate,"workload":{"iterations_per_second":0}},{**candidate,"median_average_mhz":float("nan")}):
    try:m["compare_probes"](baseline,bad)
    except ValueError:pass
    else:raise AssertionError("Invalid comparison accepted")
print("CPU driver trial comparison fixtures passed.")
