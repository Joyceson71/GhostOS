"""Bounded read-only command-center snapshot. No inference or service startup."""
from datetime import datetime,timezone
import time
import subprocess
import statistics
from pathlib import Path
from . import system_info,health_monitor,performance,wake,stt,voice
from .provider import BackendError

def clean(text,limit=120):
    return "".join(c if c.isprintable() else " " for c in str(text or ""))[:limit]

def overview(memory,project=None,now=None):
    now=int(time.time() if now is None else now)
    with memory.connect() as db:
        project_count=db.execute("SELECT count(*) FROM projects").fetchone()[0]
        chats=db.execute("SELECT count(*) FROM sessions WHERE model NOT IN ('memory-note','learning-note')").fetchone()[0]
        row=db.execute("SELECT id,name FROM projects WHERE name=?",(project,)).fetchone() if project else None
        selected=None;activity=[]
        if row:
            pid=row["id"]
            counts={r[0]:r[1] for r in db.execute("SELECT state,count(*) FROM tasks WHERE project_id=? GROUP BY state",(pid,))}
            selected={"name":clean(row["name"]),"task_counts":counts,"total":sum(counts.values()),
                      "completed":counts.get("completed",0),"unfinished":sum(v for k,v in counts.items() if k not in ("completed","cancelled"))}
            activity=[dict(r) for r in db.execute("SELECT kind,state,updated FROM actions WHERE project_id=? ORDER BY updated DESC,rowid DESC LIMIT 5",(pid,))]
        pending=db.execute("SELECT count(*) FROM reminders WHERE state='pending'").fetchone()[0]
        due=db.execute("SELECT count(*) FROM reminders WHERE state='pending' AND due<=?",(now,)).fetchone()[0]
        upcoming=[dict(r) for r in db.execute("SELECT title,due FROM reminders WHERE state='pending' ORDER BY due,id LIMIT 5")]
        for r in upcoming:r["title"]=clean(r["title"],100)
        runs=[dict(r) for r in db.execute("SELECT status,updated FROM workflow_runs ORDER BY updated DESC,rowid DESC LIMIT 3")]
    return {"registered_projects":project_count,"saved_chats":chats,"selected_project":selected,
            "pending_reminders":pending,"due_reminders":due,"upcoming":upcoming,
            "project_activity":activity,"workflow_activity":runs}

def collect(memory,backend,project=None,model=None,*,proc=Path("/proc"),pause=time.sleep,
            health=health_monitor.sample,clocks=performance.clocks,wake_status=wake.status,
            speech_status=stt.status,voice_status=voice.status,run=system_info.command):
    started=time.monotonic()
    first=system_info.cpu(system_info.read(proc/"stat"));pause(.25)
    utilization=system_info.busy(first,system_info.cpu(system_info.read(proc/"stat")))
    mem=system_info.memory(system_info.read(proc/"meminfo"))
    data=health();conditions=health_monitor.assess(data)
    freqs=clocks()
    observed=[r["current_mhz"] for r in freqs if r["current_mhz"] is not None]
    below=[r for r in freqs if r["current_mhz"] is not None and r["policy_min_mhz"] is not None and r["current_mhz"]<.8*r["policy_min_mhz"]]
    try:
        models=backend.models()
        engine={"reachable":True,"eligible_models":[clean(name,150) for name,_ in models],"selected":model or memory.get("model")}
    except (BackendError,OSError,ValueError):
        engine={"reachable":False,"eligible_models":[],"selected":model or memory.get("model")}
    engine["selected_available"]=engine["selected"] in engine["eligible_models"]
    active=run(["systemctl","--user","show","ghostos-luna.service","-p","ActiveState","--value"])
    try:listener=wake_status()
    except (OSError,ValueError,subprocess.SubprocessError):listener={"service":"unavailable","microphone":"unknown","enabled":None}
    speech=speech_status();sound=voice_status()
    return {"observed_utc":datetime.now(timezone.utc).isoformat(),
            "sample_seconds":round(time.monotonic()-started,3),
            "cpu_busy_percent":utilization,"cpu_median_reported_mhz":round(statistics.median(observed),1) if observed else None,
            "cpu_below_policy_count":len(below),"cpu_observed_count":len(observed),
            "ram":mem,"health":data,"conditions":conditions,"health_monitor":health_monitor.status(memory)["enabled"],
            "service":active.strip() if active else "unavailable","backend":engine,
            "voice":{"wake_service":listener.get("service"),"wake_state":listener.get("microphone"),
                     "stt_engine":speech.get("transcription_engine"),"tts_voice":sound.get("automatic_voice"),
                     "capture_tool":speech.get("capture_tool"),"playback_tool":sound.get("playback_present")},
            **overview(memory,project),
            "note":"Current observations, not a complete health assessment. Frequency is instantaneous; voice files do not prove microphone function. No model or commands dispatched."}

def cards(data):
    def number(value,suffix=""):
        return "Unavailable" if value is None else f"{value:g}{suffix}"
    def count_status(value):return "?" if value is None else str(value)
    health=data["health"];ram=data["ram"];backend=data["backend"];project=data["selected_project"]
    battery=", ".join(number(b["percent"],"%") for b in health["batteries"]) or "Unavailable"
    cpu_note=number(data["cpu_median_reported_mhz"]," MHz")+" reported"
    if data["cpu_below_policy_count"]:cpu_note+=" · below policy"
    selected=backend["selected"] or "No model selected"
    if backend["reachable"] and not backend["selected_available"]:selected+=" · not selected/available"
    if not backend["reachable"]:selected="Start backend in Settings"
    return [
        ("CPU",number(data["cpu_busy_percent"],"%"),cpu_note),
        ("MEMORY",number(ram["available_mib"]," MiB free"),number(ram["total_mib"]," MiB total")),
        ("STORAGE",number(health["root_used_percent"],"% used"),"Root filesystem"),
        ("BATTERY",battery,"Failed units: "+count_status(health["failed_system"])+"/"+count_status(health["failed_user"])),
        ("LOCAL AI","Online" if backend["reachable"] else "Offline / unavailable",selected),
        ("VOICE",clean(data["voice"]["wake_service"],32) or "Unknown",clean(data["voice"]["wake_state"],80)),
    ]

def summary(data):
    project=data["selected_project"]
    flags=[health_monitor.LABELS[k] for k,v in data["conditions"].items() if v is True]
    unknown=sum(v is None for v in data["conditions"].values())
    rows=["PROJECT  /  "+(project["name"] if project else "None selected")]
    if project:
        rows.append(f'{project["completed"]}/{project["total"]} tasks completed · {project["unfinished"]} unfinished')
        rows.append("  ".join(f"{k.replace('_',' ')} {v}" for k,v in sorted(project["task_counts"].items())) or "No tracked tasks.")
    rows+= [f'{data["registered_projects"]} registered projects · {data["saved_chats"]} saved chats',
            "",f'REMINDERS  /  {data["pending_reminders"]} pending · {data["due_reminders"]} due']
    for r in data["upcoming"]:
        rows.append(datetime.fromtimestamp(r["due"]).strftime("%d %b %H:%M")+"  "+r["title"])
    if not data["upcoming"]:rows.append("No pending reminders.")
    rows+=["","HEALTH  /  Alerts "+("enabled" if data["health_monitor"] else "disabled")]
    rows.append("; ".join(flags) if flags else "No configured thresholds triggered in this sample.")
    if unknown:rows.append(str(unknown)+" condition(s) unavailable.")
    rows.append("Login service: "+clean(data["service"]))
    rows+=["","RECENT ACTIVITY  /  Selected project"]
    for r in data["project_activity"]:rows.append(clean(r["kind"],40)+" · "+clean(r["state"],40)+" · "+clean(r["updated"],25)+" UTC")
    if not data["project_activity"]:rows.append("No recorded project actions.")
    for r in data["workflow_activity"]:rows.append("Workflow · "+clean(r["status"],40)+" · "+clean(r["updated"],25)+" UTC")
    rows+=["","Voice engine presence does not verify live recognition. Open System for diagnostics."]
    return "\n".join(rows)
