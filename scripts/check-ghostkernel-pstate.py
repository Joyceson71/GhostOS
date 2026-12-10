#!/usr/bin/env python3
"""Offline AMD P-State acceptance screen regressions."""
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
spec=importlib.util.spec_from_file_location("pstate",Path(__file__).with_name("ghostkernel-pstate-baseline.py"))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def reject(fn,*args):
    try:fn(*args)
    except ValueError:return
    raise AssertionError("Expected refusal")
with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp)
    pol={"cpus":"0","driver":"amd-pstate-epp","governor":"performance","epp":"performance",
         "policy_min_mhz":1100,"policy_max_mhz":4150,"hardware_max_mhz":4150}
    sample={"temperatures":[{"sensor":"k10temp","celsius":50}],"average_mhz":4000,"policy_min_mhz":1100}
    snap={"policies":[pol],"amd_pstate":"active","power_supplies":[{"type":"Mains","online":1}]}
    probe={"schema":2,"stopped":None,"cpu":0,"requested_seconds":5,"kernel":m.STOCK,
           "driver":"amd-pstate-epp","governor":"performance","amd_pstate":"active",
           "initial":sample,"samples":[sample]*3,"workload":{"iterations_per_second":1000}}
    def write(name,data):(d/name).write_text(json.dumps(data))
    write("before.json",snap);write("after.json",snap)
    for i in (1,2,3):write(f"probe-{i}.json",probe)
    base=m.summarize(d)
    candidate=copy.deepcopy(base);candidate["kernel"]=m.GHOST
    assert m.compare(base,candidate)["screening_result"]=="PASS"
    candidate["median_iterations_per_second"]=899
    assert m.compare(base,candidate)["screening_result"]=="REVIEW"
    candidate["median_iterations_per_second"]=1000
    candidate["persistent_low_frequency"]=True
    assert m.compare(base,candidate)["screening_result"]=="REVIEW"
    reject(m.compare,base,base)
    candidate["policy"]["epp"]="balance_performance"
    reject(m.compare,base,candidate)
    bad=copy.deepcopy(snap);bad["power_supplies"][0]["online"]=0
    write("after.json",bad);reject(m.summarize,d)
    write("after.json",snap)
    bad=copy.deepcopy(probe);bad["samples"][0]["average_mhz"]=None
    write("probe-2.json",bad);reject(m.summarize,d)
    bad=copy.deepcopy(probe);bad["stopped"]="thermal guard"
    write("probe-2.json",bad);reject(m.summarize,d)
    bad=copy.deepcopy(probe);bad["initial"]["temperatures"][0]["celsius"]=80
    write("probe-2.json",bad);reject(m.summarize,d)
print("P-State acceptance fixtures passed: matching baseline, regression, low frequency, mismatched policy, AC, missing samples, aborted and thermal rejection.")
