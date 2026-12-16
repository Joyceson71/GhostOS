"""Read-only telemetry and monitor-local workspace state for GhostShell."""
import json
import math
import os
from pathlib import Path
import re
import subprocess

def command(*argv):
    try:
        return subprocess.check_output(argv,timeout=2,text=True,stderr=subprocess.DEVNULL,
                                       env=dict(os.environ,LC_ALL="C")).strip()
    except (OSError,subprocess.SubprocessError,UnicodeError):
        return ""

def read(path):
    try:return path.read_text().strip()
    except (OSError,UnicodeError):return ""

def volume(text):
    match=re.fullmatch(r"Volume: ([0-9]+(?:\.[0-9]+)?)( \[MUTED\])?",text)
    if not match:return "Unavailable"
    try:value=float(match[1])
    except ValueError:return "Unavailable"
    if not math.isfinite(value) or not 0<=value<=10:return "Unavailable"
    return f"{round(value*100)}%"+(" (muted)" if match[2] else "")

def network(text):
    types={"wifi":"Wi-Fi","ethernet":"Ethernet","gsm":"Mobile","wwan":"Mobile"}
    active=set()
    for line in text.splitlines():
        kind,sep,state=line.partition(":")
        if sep and kind in types and state in ("connected","connected (externally)"):
            active.add(types[kind])
    return ", ".join(sorted(active)) if active else ("Disconnected" if text else "Unavailable")

def memory(text):
    values={}
    for line in text.splitlines():
        match=re.fullmatch(r"(MemTotal|MemAvailable):\s+(\d+)\s+kB",line)
        if match:values[match[1]]=int(match[2])
    total,available=values.get("MemTotal",0),values.get("MemAvailable",-1)
    if not 0<=available<=total or not total:return "Unavailable"
    return f"{round(100*(total-available)/total)}% used"

def battery(root=Path("/sys/class/power_supply")):
    rows=[]
    for path in sorted(root.glob("*")):
        if read(path/"type")!="Battery":continue
        try:capacity=int(read(path/"capacity"))
        except ValueError:continue
        if not 0<=capacity<=100:continue
        status=read(path/"status")
        rows.append((capacity,status if status in ("Charging","Discharging","Full","Not charging") else "Unknown"))
    if not rows:return "Power","No battery data"
    # Multiple battery percentages are listed, not averaged without capacity weights.
    label=f"{rows[0][0]}%" if len(rows)==1 else "Battery"
    return label,", ".join(f"{level}% {status.lower()}" for level,status in rows)

def telemetry(query=command,proc=Path("/proc"),power=Path("/sys/class/power_supply")):
    level,status=battery(power)
    brightness=query("brightnessctl","-m","-c","backlight")
    match=re.search(r",([0-9]{1,3})%,",brightness)
    bluetooth=query("bluetoothctl","show")
    powered=re.search(r"^\s*Powered: (yes|no)\s*$",bluetooth,re.M)
    return {"battery_label":level,"battery":status,
            "audio":volume(query("wpctl","get-volume","@DEFAULT_AUDIO_SINK@")),
            "microphone":volume(query("wpctl","get-volume","@DEFAULT_AUDIO_SOURCE@")),
            "network":network(query("nmcli","-t","-f","TYPE,STATE","device","status")),
            "brightness":match[1]+"%" if match and int(match[1])<=100 else "Unavailable",
            "bluetooth":("On" if powered[1]=="yes" else "Off") if powered else "Unavailable",
            "memory":memory(read(proc/"meminfo"))}

def workspace_snapshot(query=command):
    try:
        monitors=json.loads(query("hyprctl","-j","monitors"))
        workspaces=json.loads(query("hyprctl","-j","workspaces"))
        if not isinstance(monitors,list) or not isinstance(workspaces,list):return [],[]
        return monitors,workspaces
    except (ValueError,TypeError):return [],[]

def monitor_state(geometry,monitors,workspaces):
    """Match GDK logical geometry exactly; ambiguous/missing matches fail closed."""
    matches=[]
    for row in monitors:
        try:
            if not isinstance(row,dict):continue
            x,y,w,h,scale,transform=(row[k] for k in ("x","y","width","height","scale","transform"))
            if any(type(v) not in (int,float) or not math.isfinite(v) for v in (x,y,w,h,scale,transform)):continue
            if not 0<scale<=8 or w<=0 or h<=0 or transform not in range(8):continue
            if transform%2:w,h=h,w
            if (x,y,round(w/scale),round(h/scale))==tuple(geometry):matches.append(row)
        except (KeyError,TypeError,ValueError,OverflowError):continue
    if len(matches)!=1:return None,None,set()
    row=matches[0];name=row.get("name")
    if not isinstance(name,str) or not name:return None,None,set()
    active=row.get("activeWorkspace")
    ident=active.get("id") if isinstance(active,dict) else None
    occupied={w["id"] for w in workspaces if isinstance(w,dict) and w.get("monitor")==name
              and type(w.get("id")) is int and type(w.get("windows")) is int and w["windows"]>0}
    return name,ident if type(ident) is int else None,occupied

def cpu_sample(text):
    """Aggregate Linux CPU jiffies; guest times already included in user/nice."""
    fields=text.splitlines()
    if not fields:return None
    row=fields[0].split()
    if len(row)<9 or row[0]!="cpu":return None
    try:values=[int(v) for v in row[1:9]]
    except ValueError:return None
    if any(v<0 for v in values):return None
    return tuple(values)

def cpu_usage(previous,current):
    if previous is None or current is None:return "Unavailable"
    changes=[b-a for a,b in zip(previous,current)]
    total=sum(changes)
    if total<=0 or min(changes)<0:return "Unavailable"
    return f"{round(100*(total-changes[3]-changes[4])/total)}%"

def cpu_temperature(root=Path("/sys/class/hwmon")):
    """Only identified CPU sensors; never mislabel a GPU/NVMe sensor."""
    values=[]
    for path in root.glob("hwmon*"):
        name=read(path/"name")
        if name not in ("k10temp","coretemp","zenpower","cpu_thermal"):continue
        for sensor in path.glob("temp*_input"):
            try:v=int(read(sensor))
            except ValueError:continue
            if -20000<=v<=150000:values.append(v)
    return f"{max(values)/1000:.1f} °C" if values else "Unavailable"

class Sampler:
    def __init__(self):self.previous=None;self.secondary={}
    def reset(self):self.previous=None;self.secondary={}
    def sample(self,query=command,proc=Path("/proc"),power=Path("/sys/class/power_supply"),hwmon=Path("/sys/class/hwmon"),full=True):
        # Hidden controls need no repeated external command queries. Keep battery,
        # CPU, memory and temperature fresh; refresh controls on open or events.
        if full or not self.secondary:
            self.secondary=telemetry(query,proc,power)
        result=dict(self.secondary)
        level,status=battery(power)
        result.update(battery_label=level,battery=status,memory=memory(read(proc/"meminfo")))
        now=cpu_sample(read(proc/"stat"))
        result.update(cpu=cpu_usage(self.previous,now),temperature=cpu_temperature(hwmon))
        self.previous=now
        return result

def running_apps(clients,monitor):
    """Bounded window summaries, no title markup or shell evaluation."""
    if not isinstance(clients,list) or type(monitor) is not int:return []
    result=[]
    for row in clients[:2048]:
        if not isinstance(row,dict) or row.get("mapped") is not True or row.get("monitor")!=monitor:continue
        address=row.get("address")
        if not isinstance(address,str) or not re.fullmatch(r"0x[0-9a-fA-F]{1,16}",address):continue
        title=row.get("title") or row.get("class") or "Window"
        if not isinstance(title,str):continue
        title=" ".join(title.split())[:80]
        result.append((address,title))
    return result[:64]

def control_command(kind,value):
    if kind=="mute" and value is None:return ["wpctl","set-mute","@DEFAULT_AUDIO_SINK@","toggle"]
    if type(value) is not int:raise ValueError("Expected an integer percentage")
    if kind=="volume" and 0<=value<=100:return ["wpctl","set-volume","@DEFAULT_AUDIO_SINK@",f"{value}%"]
    if kind=="brightness" and 5<=value<=100:return ["brightnessctl","-c","backlight","set",f"{value}%"]
    raise ValueError("Unsupported or out of range control")

def percentage(text):
    if not isinstance(text,str):return None
    match=re.fullmatch(r"(\d{1,3})%(?: \(muted\))?",text)
    return min(100,int(match[1])) if match else None

def focus_window(address):
    if not isinstance(address,str) or not re.fullmatch(r"0x[0-9a-fA-F]{1,16}",address):raise ValueError("Invalid window address")
    return ["hyprctl","eval",f'local w=hl.get_window("address:{address}"); if w then hl.dispatch(hl.dsp.focus({{window=w}})) end']


class ResumeDetector:
    """Detect a sleep interval from CLOCK_BOOTTIME minus CLOCK_MONOTONIC."""
    def __init__(self,delta):self.delta=delta
    def update(self,delta):
        resumed=delta-self.delta>1
        self.delta=delta
        return resumed


def apply_control(kind,value,runner=subprocess.run):
    """Only execute a bounded, user-selected control action."""
    argv=control_command(kind,value)
    try:
        runner(argv,timeout=3,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        return True
    except (OSError,subprocess.SubprocessError):return False
