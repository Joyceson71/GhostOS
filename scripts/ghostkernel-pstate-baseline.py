#!/usr/bin/env python3
"""Collect or compare bounded AMD P-State CPU baselines. Never changes policy."""
import argparse
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
TOOL=ROOT/"tools/ghost-performance"
STOCK="7.3.7-arch1-1"
GHOST="7.3.7-arch1-1.1-ghostos"
POLICY_FIELDS=("driver","governor","epp","policy_min_mhz","policy_max_mhz","hardware_max_mhz")
SENSORS={"k10temp","coretemp","zenpower","cpu_thermal"}

def load(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size>262144:
        raise ValueError("Expected bounded regular JSON report: "+str(path))
    return json.loads(path.read_text())

def number(value,low,high):
    if type(value) not in (int,float) or not math.isfinite(value) or not low<=value<=high:
        raise ValueError("Missing or invalid numeric evidence")
    return value

def temp(sample):
    values=[number(r["celsius"],-40,150) for r in sample["temperatures"] if r["sensor"] in SENSORS]
    if not values or max(values)>=80:raise ValueError("Missing or unsafe CPU temperature")
    return max(values)

def policy(snapshot,cpu):
    rows=[r for r in snapshot["policies"] if str(cpu) in r["cpus"].split()]
    if len(rows)!=1:raise ValueError("Ambiguous CPU policy")
    row=rows[0]
    fields={k:row.get(k) for k in POLICY_FIELDS}
    if fields["driver"]!="amd-pstate-epp" or snapshot["amd_pstate"]!="active":
        raise ValueError("This comparison requires AMD P-State active mode")
    if not fields["governor"] or not fields["epp"]:raise ValueError("Governor or EPP unknown")
    for k in POLICY_FIELDS[3:]:number(fields[k],1,20000)
    if not fields["policy_min_mhz"]<=fields["policy_max_mhz"]<=fields["hardware_max_mhz"]:
        raise ValueError("Invalid frequency policy range")
    mains=[r["online"] for r in snapshot["power_supplies"] if r["type"]=="Mains"]
    if not mains or any(type(x) is not int or x not in (0,1) for x in mains):
        raise ValueError("AC power state unknown")
    # Compare on AC to avoid comparing dissimilar battery power limits.
    if not any(mains):raise ValueError("AC-powered baseline required")
    return {"amd_pstate":"active","ac_online":True,**fields}

def summarize(directory):
    before=load(directory/"before.json");after=load(directory/"after.json")
    runs=[load(directory/f"probe-{i}.json") for i in (1,2,3)]
    first=runs[0]
    cpu=first["cpu"];seconds=first["requested_seconds"];kernel=first["kernel"]
    if type(cpu) is not int or not 0<=cpu<4096 or seconds!=5 or kernel not in (STOCK,GHOST):
        raise ValueError("Expected pinned stock or GhostKernel, five-second probe")
    start=policy(before,cpu)
    if policy(after,cpu)!=start:raise ValueError("Power policy changed during capture")
    throughput=[];freq=[];starts=[];peaks=[]
    for r in runs:
        if r["schema"]!=2 or r["stopped"] is not None or r["cpu"]!=cpu or r["requested_seconds"]!=seconds or r["kernel"]!=kernel:
            raise ValueError("Incomplete or inconsistent CPU probe")
        if any(r[k]!=start[k] for k in ("driver","governor","amd_pstate")):
            raise ValueError("Probe policy differs from snapshots")
        samples=r["samples"]
        if len(samples)<3:raise ValueError("Insufficient frequency samples")
        starts.append(temp(r["initial"]))
        peaks.append(max([starts[-1]]+[temp(x) for x in samples]))
        av=[number(x["average_mhz"],1,20000) for x in samples]
        if any(abs(number(x["policy_min_mhz"],1,20000)-start["policy_min_mhz"])>.02 for x in samples):
            raise ValueError("Frequency floor changed")
        freq.append(round(statistics.median(av),2))
        throughput.append(number(r["workload"]["iterations_per_second"],1,10**10))
    low=any(all(x["average_mhz"]<.8*start["policy_min_mhz"] for x in r["samples"]) for r in runs)
    return {"kernel":kernel,"cpu":cpu,"seconds":seconds,"policy":start,"runs":3,
            "frequency_mhz":freq,"median_frequency_mhz":statistics.median(freq),
            "iterations_per_second":throughput,"median_iterations_per_second":statistics.median(throughput),
            "initial_cpu_temp_c":starts,"peak_cpu_temp_c":max(peaks),
            "persistent_low_frequency":low}

def compare(base,ghost):
    if base["kernel"]!=STOCK or ghost["kernel"]!=GHOST:raise ValueError("Compare stock baseline to running GhostKernel")
    if any(base[k]!=ghost[k] for k in ("cpu","seconds","policy","runs")):
        raise ValueError("CPU, workload or power policy differs")
    if abs(statistics.median(base["initial_cpu_temp_c"])-statistics.median(ghost["initial_cpu_temp_c"]))>5:
        raise ValueError("Starting CPU temperatures differ by more than 5 C")
    ratio=ghost["median_iterations_per_second"]/base["median_iterations_per_second"]
    return {"baseline":base,"candidate":ghost,"throughput_ratio":round(ratio,4),
            "screening_result":"PASS" if ratio>=.9 and not base["persistent_low_frequency"] and not ghost["persistent_low_frequency"] else "REVIEW",
            "note":"Provisional 10% regression screen only. Short CPU-bound Python workload; not energy, battery, multicore or thermal validation."}

def capture(cpu):
    if os.geteuid()==0 or cpu not in os.sched_getaffinity(0):raise ValueError("Normal user and available CPU required")
    if os.uname().release not in (STOCK,GHOST):raise ValueError("Unexpected running kernel")
    work=ROOT/"work/ghostkernel"
    work.mkdir(parents=True,exist_ok=True)
    directory=Path(tempfile.mkdtemp(prefix="pstate-baseline.",dir=work))
    def collect(name,*args):
        with (directory/name).open("x") as f:
            subprocess.run([str(TOOL),*args],stdout=f,check=True,timeout=20)
    collect("before.json","--power-audit")
    policy(load(directory/"before.json"),cpu)
    for i in (1,2,3):
        collect(f"probe-{i}.json","--cpu-probe","--cpu",str(cpu),"--seconds","5")
        if load(directory/f"probe-{i}.json")["stopped"] is not None:
            raise ValueError("CPU probe stopped; incomplete evidence retained at "+str(directory))
        if i<3:time.sleep(2)
    collect("after.json","--power-audit")
    return {"evidence":str(directory),"summary":summarize(directory)}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    q=sub.add_parser("capture");q.add_argument("--cpu",type=int,default=0)
    q=sub.add_parser("summary");q.add_argument("directory",type=Path)
    q=sub.add_parser("compare");q.add_argument("stock",type=Path);q.add_argument("ghost",type=Path)
    a=p.parse_args()
    try:
        r=capture(a.cpu) if a.action=="capture" else summarize(a.directory) if a.action=="summary" else compare(summarize(a.stock),summarize(a.ghost))
        print(json.dumps(r,indent=2))
    except (ValueError,OSError,KeyError,TypeError,subprocess.SubprocessError) as e:p.exit(1,"BLOCKED: "+str(e)+"\n")
if __name__=="__main__":main()
