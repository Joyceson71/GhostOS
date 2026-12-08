"""Read-only host observations; no remote calls, raw logs or repairs."""
from collections import defaultdict
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

def read(path,limit=65536):
    try:
        with path.open("r",encoding="utf-8",errors="replace") as stream:return stream.read(limit)
    except OSError:return ""

def number(text,low=0,high=None):
    try:value=int(text.strip())
    except (ValueError,AttributeError):return None
    return value if value>=low and (high is None or value<=high) else None

def memory(text):
    values={k:int(v) for k,v in re.findall(r"(?m)^(\w+):\s+(\d+)\s+kB",text)}
    result={}
    for name,key in (("total_mib","MemTotal"),("available_mib","MemAvailable"),("swap_total_mib","SwapTotal"),("swap_free_mib","SwapFree")):
        result[name]=round(values[key]/1024,1) if key in values else None
    for name,total,free in (("used_mib","MemTotal","MemAvailable"),("swap_used_mib","SwapTotal","SwapFree")):
        result[name]=round((values[total]-values[free])/1024,1) if total in values and free in values and values[total]>=values[free] else None
    return result

def cpu(text):
    try:
        row=text.splitlines()[0].split()
        if row[0]!="cpu" or len(row)<9:return None
        values=list(map(int,row[1:9]))
        return sum(values),sum(values[3:5])
    except (ValueError,IndexError):return None

def busy(first,last):
    if first is None or last is None:return None
    total=last[0]-first[0];idle=last[1]-first[1]
    return round(100*(total-idle)/total,1) if total>0 and 0<=idle<=total else None

def command(args):
    try:
        result=subprocess.run(args,capture_output=True,text=True,timeout=3,env=dict(os.environ,LC_ALL="C",SYSTEMD_COLORS="0"))
        return result.stdout if result.returncode==0 and len(result.stdout)<=262144 else None
    except (OSError,subprocess.SubprocessError,UnicodeError):return None

def count_units(text):
    return None if text is None else sum(bool(line.strip()) for line in text.splitlines())

def processes(proc,uid):
    groups=defaultdict(int);readable=0;examined=0
    for path in proc.glob("[0-9]*"):
        if examined>=1024:break
        examined+=1
        try:
            if path.stat().st_uid!=uid:continue
        except OSError:continue
        name=read(path/"comm",128).strip()
        rss=re.search(r"(?m)^VmRSS:\s+(\d+)\s+kB",read(path/"status",8192))
        if rss and name:
            name="".join(c for c in name if c.isprintable())[:40]
            groups[name]+=int(rss[1]);readable+=1
    return {"readable_own_processes":readable,"examined":examined,
            "top_rss_groups":[{"name":name,"rss_mib":round(value/1024,1)} for name,value in sorted(groups.items(),key=lambda x:-x[1])[:5]]}

def collect(proc=Path("/proc"),sys=Path("/sys"),run=command,pause=time.sleep,disk=shutil.disk_usage):
    first=cpu(read(proc/"stat"));pause(.5);last=cpu(read(proc/"stat"))
    mem=memory(read(proc/"meminfo"))
    gpus=[]
    for path in sorted((sys/"class/drm").glob("card[0-9]*/device/gpu_busy_percent"))[:8]:
        value=number(read(path),high=100)
        if value is not None:gpus.append(value)
    batteries=[];ac=[]
    for path in sorted((sys/"class/power_supply").glob("*"))[:16]:
        kind=read(path/"type",128).strip()
        if kind=="Battery":
            status=read(path/"status",128).strip()
            batteries.append({"percent":number(read(path/"capacity"),high=100),"status":status if status in ("Charging","Discharging","Full","Not charging","Unknown") else None})
        elif kind in ("Mains","USB","USB_C"):
            value=number(read(path/"online"),high=1)
            if value is not None:ac.append(bool(value))
    interfaces=[]
    for path in sorted((sys/"class/net").glob("*"))[:64]:
        if path.name=="lo":continue
        state=read(path/"operstate",128).strip()
        interfaces.append(state if state in ("up","down","unknown","dormant","lowerlayerdown","notpresent","testing") else None)
    unit_args=["--failed","--plain","--no-legend","--no-pager"]
    boot=run(["systemd-analyze","time"])
    boot_times={}
    for val,part in re.findall(r"([\d.]+)s \((firmware|loader|kernel|initrd|userspace)\)",boot or ""):
        boot_times[part]=float(val)
    match=re.search(r"= ([\d.]+)s",boot or "")
    if match:boot_times["total"]=float(match[1])
    try:
        usage=disk("/")
        storage={"total_mib":round(usage.total/1048576),"free_mib":round(usage.free/1048576),"used_percent":round(100*usage.used/usage.total,1) if usage.total else None}
    except OSError:storage=None
    pressure={}
    for kind in ("cpu","memory","io"):
        pressure[kind]={k:float(v) for k,v in re.findall(r"(?m)^(some|full) avg10=([\d.]+)",read(proc/"pressure"/kind))}
    return {"schema":1,"observed_utc":datetime.now(timezone.utc).isoformat(),"cpu_busy_percent":busy(first,last),
            "cpu_sample_seconds":.5,"logical_cpus":os.cpu_count(),"memory":mem,"pressure_avg10":pressure,
            "gpu_busy_percent":gpus or None,"root_storage":storage,"batteries":batteries,
            "external_power":any(ac) if ac else None,
            "network":{"non_loopback_interfaces":len(interfaces),"up":interfaces.count("up"),"unknown":interfaces.count(None)+interfaces.count("unknown"),
                       "note":"Link state only; internet reachability not tested"},
            "boot_seconds":boot_times or None,"failed_units":{"system":count_units(run(["systemctl",*unit_args])),
                       "user":count_units(run(["systemctl","--user",*unit_args]))},
            "process_memory":processes(proc,os.getuid()),
            "note":"Snapshot only. RSS group totals can double-count shared pages. Null means unavailable; empty GPU/battery data may mean unsupported hardware. No addresses, command lines or raw logs."}

def findings(data):
    result=[]
    mem=data["memory"];storage=data["root_storage"];units=data["failed_units"]
    if mem["available_mib"] is not None and mem["available_mib"]<512:result.append("Available memory below 512 MiB.")
    if storage and storage["used_percent"] is not None and storage["used_percent"]>=90:result.append("Root filesystem usage is at least 90%.")
    for scope in ("system","user"):
        if units[scope] is not None and units[scope]>0:result.append(f"{scope.capitalize()} failed units: {units[scope]}.")
    if any(b["percent"] is not None and b["percent"]<=15 and b["status"]=="Discharging" for b in data["batteries"]):result.append("A discharging battery is at or below 15%.")
    return result

def prompt_for(data,query):
    if not isinstance(query,str) or not query.strip() or len(query)>600:raise ValueError("Question must be 1–600 characters")
    # Process names are arbitrary user-controlled strings; exclude them and
    # exact timestamps from inference. Only explicit diagnose shares metrics.
    public={k:v for k,v in data.items() if k not in ("process_memory","observed_utc")}
    prompt="Use only the supplied measured snapshot for system facts. Null means unavailable. Do not infer internet connectivity or diagnose a fault from a single sample. Provide cautious, read-only advice; no commands have been run by you.\nQuestion: "+query+"\nMeasured data: "+json.dumps(public,separators=(",",":"))
    if len(prompt)>3800:raise ValueError("System snapshot exceeds inference budget")
    return prompt
