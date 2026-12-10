#!/usr/bin/env python3
"""Bounded, read-only snapshots of Luna user services; no workload is launched."""
import argparse
import json
from datetime import datetime,timezone
import re
import subprocess
import time

BUDGETS={"ghostos-luna.service":512,"ghostos-luna-ui.service":256,"ghostos-luna-wake.service":128}
FIELDS=("Id","ActiveState","InvocationID","CPUUsageNSec","MemoryCurrent","MemoryPeak","TasksCurrent","TasksMax")
def number(value):
    if re.fullmatch(r"[0-9]{1,20}",value or ""):
        n=int(value)
        if n<2**64-1:return n
    return None
def parse(text):
    result={}
    for block in re.split(r"\n\s*\n",text.strip()):
        if not block:continue
        row={}
        for line in block.splitlines():
            key,sep,value=line.partition("=")
            if not sep or key not in FIELDS or key in row:raise ValueError("Unexpected property record")
            row[key]=value
        name=row.get("Id")
        if name not in BUDGETS or name in result or set(row)!=set(FIELDS):raise ValueError("Unexpected unit inventory")
        invocation=row["InvocationID"]
        if invocation and not re.fullmatch("[0-9a-f]{32}",invocation):raise ValueError("Invalid invocation ID")
        active=row["ActiveState"]=="active"
        result[name]={"state":row["ActiveState"],"invocation":invocation or None,
            "cpu_ns":number(row["CPUUsageNSec"]) if active else None,
            "memory_bytes":number(row["MemoryCurrent"]) if active else None,
            "memory_peak_bytes":number(row["MemoryPeak"]) if active else None,
            "tasks":number(row["TasksCurrent"]) if active else None,
            "installed_tasks_max":number(row["TasksMax"])}
    if set(result)!=set(BUDGETS):raise ValueError("Missing units")
    return result
def sample():
    started=time.monotonic_ns()
    p=subprocess.run(["systemctl","--user","show",*BUDGETS,*["-p"+k for k in FIELDS]],capture_output=True,text=True,timeout=5)
    finished=time.monotonic_ns()
    if p.returncode or len(p.stdout)>32768:raise ValueError("User service accounting unavailable")
    return (started+finished)//2,parse(p.stdout)
def interval(before,after,elapsed_ns):
    if elapsed_ns<=0 or before["state"]!="active" or after["state"]!="active" or not before["invocation"] or before["invocation"]!=after["invocation"]:return None
    a,b=before["cpu_ns"],after["cpu_ns"]
    if a is None or b is None or b<a:return None
    return round((b-a)*100/elapsed_ns,3)
def summarize(samples):
    report={}
    for name,budget in BUDGETS.items():
        rows=[snapshot[name] for _,snapshot in samples]
        latest=rows[-1]
        cpu=[interval(a[name],b[name],t2-t1) for (t1,a),(t2,b) in zip(samples,samples[1:])]
        def peak(field):
            values=[r[field] for r in rows if r[field] is not None]
            return max(values,default=None)
        peak_tasks=peak("tasks")
        report[name]={"state":latest["state"],"proposed_tasks_max":budget,
          "installed_tasks_max":latest["installed_tasks_max"],
          "installed_budget_matches":latest["installed_tasks_max"]==budget,
          "observed_peak_tasks":peak_tasks,"observed_peak_memory_bytes":peak("memory_bytes"),
          "reported_lifetime_memory_peak_bytes":latest["memory_peak_bytes"],
          "cpu_percent_of_one_core_intervals":cpu,
          "sampled_task_budget_exceeded":None if peak_tasks is None else peak_tasks>budget}
    return report
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--samples",type=int,default=5);p.add_argument("--interval",type=float,default=1)
    a=p.parse_args()
    if not 2<=a.samples<=30 or not 0.5<=a.interval<=5:p.error("Use 2–30 samples, 0.5–5 seconds apart")
    try:
        samples=[]
        for i in range(a.samples):
            if i:time.sleep(a.interval)
            samples.append(sample())
        print(json.dumps({"schema":1,"observed_utc":datetime.now(timezone.utc).isoformat(),"sample_count":len(samples),
            "elapsed_seconds":round((samples[-1][0]-samples[0][0])/1e9,3),"services":summarize(samples),
            "scope":"Passive sampled accounting; no workload, no peak guarantee, no service changes. CPU may exceed 100% across cores."},indent=2))
    except (OSError,ValueError,subprocess.SubprocessError) as exc:p.exit(1,"BLOCKED: "+str(exc)+"\n")
if __name__=="__main__":main()
