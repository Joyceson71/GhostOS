"""Low-frequency, opt-in local health alerts. No repairs or inference."""
from pathlib import Path
import json
import re
import shutil
import subprocess
import time
from . import system_info,wake_worker

INTERVAL=120
COOLDOWN=1800
THRESHOLDS={"cpu_pressure":20,"memory_pressure":5,"available_mib":512,"root_used_percent":90,"battery_percent":15}
CODES=("cpu_pressure","memory_pressure","low_memory","low_disk","low_battery","failed_system","failed_user")
LABELS={"cpu_pressure":"Sustained CPU contention","memory_pressure":"Sustained memory stalls",
        "low_memory":"Low available RAM","low_disk":"Root filesystem nearly full",
        "low_battery":"Low discharging battery","failed_system":"Failed system units","failed_user":"Failed user units"}

def enabled(memory):return memory.get("health_monitor","off")=="on"
def mode(memory,on):
    if type(on) is not bool:raise ValueError("Use on or off")
    memory.set("health_monitor","on" if on else "off")
    return {"enabled":on,"interval_seconds":INTERVAL}

def pressure(proc,kind,field):
    text=system_info.read(proc/"pressure"/kind,4096)
    match=re.search(r"(?m)^"+field+r" avg10=([0-9]+(?:\.[0-9]+)?)\b",text)
    if not match:return None
    value=float(match[1])
    return value if 0<=value<=100 else None

def sample(proc=Path("/proc"),sys=Path("/sys"),run=system_info.command,disk=shutil.disk_usage):
    mem=system_info.memory(system_info.read(proc/"meminfo"))
    try:
        usage=disk("/")
        used=round(100*usage.used/usage.total,1) if usage.total else None
    except OSError:used=None
    batteries=[]
    for path in sorted((sys/"class/power_supply").glob("*"))[:16]:
        if system_info.read(path/"type",128).strip()!="Battery":continue
        percent=system_info.number(system_info.read(path/"capacity",128),high=100)
        status=system_info.read(path/"status",128).strip()
        batteries.append({"percent":percent,"discharging":True if status=="Discharging" else False if status in ("Charging","Full","Not charging") else None})
    args=["--failed","--plain","--no-legend","--no-pager"]
    return {"cpu_pressure":pressure(proc,"cpu","some"),"memory_pressure":pressure(proc,"memory","full"),
            "available_mib":mem["available_mib"],"root_used_percent":used,"batteries":batteries,
            "failed_system":system_info.count_units(run(["systemctl",*args])),
            "failed_user":system_info.count_units(run(["systemctl","--user",*args]))}

def assess(data):
    def high(key,limit):
        v=data.get(key)
        return None if v is None else v>=limit
    def low(key,limit):
        v=data.get(key)
        return None if v is None else v<limit
    batteries=data.get("batteries",[])
    battery=True if any(b["discharging"] is True and b["percent"] is not None and b["percent"]<=15 for b in batteries) else (
        False if batteries and all(b["discharging"] is False or (b["discharging"] is True and b["percent"] is not None) for b in batteries) else None)
    return {"cpu_pressure":high("cpu_pressure",20),"memory_pressure":high("memory_pressure",5),
            "low_memory":low("available_mib",512),"low_disk":high("root_used_percent",90),
            "low_battery":battery,"failed_system":high("failed_system",1),"failed_user":high("failed_user",1)}

def notify(count):
    result=subprocess.run(["notify-send","--app-name=Luna","--urgency=normal","--icon=dialog-warning","Luna system health",
        str(count)+" sustained health condition"+("s" if count!=1 else "")+" detected. Open Luna System to review."],
        stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=4)
    return result.returncode==0

class Monitor:
    def __init__(self,memory):
        self.memory=memory;self.streak={};self.last_sample=None
        self.last_attempt=0.;self.was_enabled=False
    def poll(self,now=None,collect=sample,eligible=wake_worker.local_session,send=notify):
        now=time.monotonic() if now is None else now
        if not enabled(self.memory):
            self.streak.clear();self.last_sample=None;self.was_enabled=False;return 0
        if not self.was_enabled or (self.last_sample is not None and now-self.last_sample>INTERVAL*2.5):
            self.streak.clear()
        self.was_enabled=True
        if self.last_sample is not None and now-self.last_sample<INTERVAL:return 0
        data=collect();states=assess(data);self.last_sample=now
        for code in CODES:self.streak[code]=min(2,self.streak.get(code,0)+1) if states[code] is True else 0
        confirmed=[code for code in CODES if self.streak[code]>=2]
        # One global cooldown, persisted across login-service restarts.
        # Use UTC wall clock only for persistent throttling, never for samples.
        wall=int(time.time())
        try:last=int(self.memory.get("health_last_attempt","0"))
        except (TypeError,ValueError):last=0
        if last>wall:last=wall;self.memory.set("health_last_attempt",wall)
        outcome="not_needed"
        if confirmed:
            if (self.last_attempt>0 and now-self.last_attempt<COOLDOWN) or (last>0 and wall-last<COOLDOWN):outcome="cooldown"
            elif not eligible()[0]:outcome="session_unavailable"
            elif not enabled(self.memory):outcome="disabled"
            else:
                self.last_attempt=now;self.memory.set("health_last_attempt",wall)
                try:outcome="notified" if send(len(confirmed)) is True else "failed"
                except (OSError,subprocess.SubprocessError):outcome="failed"
        report={"observed_epoch":wall,"measurements":data,"conditions":states,"confirmed":confirmed,"notification":outcome}
        self.memory.set("health_latest",json.dumps(report,separators=(",",":")))
        return len(confirmed) if outcome=="notified" else 0

def status(memory):
    try:latest=json.loads(memory.get("health_latest","null"))
    except (TypeError,ValueError):latest=None
    if isinstance(latest,dict):
        stamp=latest.get("observed_epoch")
        latest["stale"]=not isinstance(stamp,(int,float)) or not 0<=time.time()-stamp<=INTERVAL*2.5
    else:latest=None
    return {"enabled":enabled(memory),"interval_seconds":INTERVAL,"notification_cooldown_seconds":COOLDOWN,
            "thresholds":THRESHOLDS,"latest":latest,"note":"Two consecutive samples required; PSI measures stalls, not utilization. Unknown readings do not trigger alerts. No history, automatic repair or model inference."}
