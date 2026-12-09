"""Manage the optional user-owned offline wake-word service."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from . import stt

UNIT="ghostos-luna-wake.service"

def systemctl(*args):
    return subprocess.run(["systemctl","--user",*args],capture_output=True,text=True,timeout=20)

def runtime_state(data,now=None):
    now=time.monotonic() if now is None else now
    if not isinstance(data,dict):return "status unavailable",{}
    stamp=data.get("heartbeat_monotonic")
    if type(stamp) not in (int,float) or not 0<=now-stamp<=30:return "status stale or unavailable",{}
    state=data.get("state")
    if not isinstance(state,str) or len(state)>120:return "status unavailable",{}
    fields=("capture_restarts","decoded_frames","gated_frames","whisper_checks","frames","utterances","detections","activation_requests","last_event","input_dbfs","peak_dbfs")
    return state,{k:data[k] for k in fields if k in data}

def status():
    try:
        enabled=systemctl("is-enabled",UNIT).stdout.strip()
        active=systemctl("is-active",UNIT).stdout.strip()
    except (OSError,subprocess.SubprocessError):enabled=active="unavailable"
    state="off" if active!="active" else "starting"
    diagnostics={}
    runtime=os.environ.get("XDG_RUNTIME_DIR")
    if active=="active" and runtime:
        try:
            raw=(Path(runtime)/"ghostos-luna-wake/status.json").read_text()
            if len(raw)<2048:
                state,diagnostics=runtime_state(json.loads(raw))
        except (OSError,ValueError,KeyError,TypeError):pass
    return {"enabled":enabled=="enabled","service":active,"microphone":state,"word":"Luna / Hey Luna","diagnostics":diagnostics,
            "note":"Local recognition only; opens or focuses the workspace. Pauses while workspace is focused or busy, or session locked."}

def control(operation):
    if operation=="status":return status()
    if operation=="enable":
        if not all(stt.status()[k] for k in ("engine_present","model_present","capture_tool")):
            raise ValueError("Offline speech engine missing; run luna stt-status")
        if not all(shutil.which(x) for x in ("loginctl","gdbus","pactl","pgrep","hyprctl")):raise ValueError("Wake-word session tools unavailable")
    if operation not in ("enable","disable"):raise ValueError("Unknown wake operation")
    result=systemctl(operation,"--now",UNIT)
    if result.returncode:raise ValueError("Wake service change failed: "+result.stderr.strip()[:250])
    return status()

def serve():
    python,model=stt.paths()
    if not python.is_file() or not model.is_dir():raise ValueError("Offline speech model missing")
    worker=Path(__file__).with_name("wake_worker.py")
    os.execv(str(python),[str(python),"-I",str(worker),str(model)])
