#!/usr/bin/env python3
"""Resource profiler parser and restart/counter regression fixtures."""
from pathlib import Path
import runpy
m=runpy.run_path(str(Path(__file__).with_name("luna-service-profile.py")))
names=m["BUDGETS"]
def row(name,state="active",invocation="a"*32,cpu="1000000000",tasks="2"):
    return "\n".join(f"{k}={v}" for k,v in zip(m["FIELDS"],(name,state,invocation,cpu,"1024","2048",tasks,"8598")))
good="\n\n".join(row(n) for n in names)
a=m["parse"](good)
name=next(iter(names));before=a[name]
assert m["interval"](before,dict(before,cpu_ns=1500000000),1000000000)==50
assert m["interval"](before,dict(before,invocation="b"*32),1000000000) is None
assert m["interval"](before,dict(before,cpu_ns=1),1000000000) is None
assert m["interval"](before,dict(before,state="inactive"),1000000000) is None
assert m["interval"](before,before,0) is None
assert m["number"]("18446744073709551615") is None
assert m["number"]("[not set]") is None
assert m["number"]("infinity") is None
for bad in ("",good+"\n\n"+row(name),good.replace("TasksMax=8598","TasksMax=1\nTasksMax=2",1),good.replace("InvocationID="+"a"*32,"InvocationID=invalid",1),good.replace("Id="+name,"Id=other.service",1)):
    try:m["parse"](bad)
    except ValueError:pass
    else:raise AssertionError("Malformed unit inventory accepted")
b=m["parse"]("\n\n".join(row(n,"inactive","",tasks="[not set]") for n in names))
report=m["summarize"]([(0,a),(1000000000,b)])
assert report[name]["cpu_percent_of_one_core_intervals"]==[None]
assert report[name]["observed_peak_tasks"]==2 and not report[name]["installed_budget_matches"]
print("Luna profiler fixtures passed: unit identity, unknown values, restarts, counter resets and budget comparisons.")
