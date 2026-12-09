"""Offline wake-word worker; microphone frames and recognition results stay in RAM."""
import json
import os
from pathlib import Path
import selectors
import signal
import subprocess
import sys
import time

APP="org.ghostos.LunaWorkspace"
UI="ghostos-luna-ui.service"
MIN_CONFIDENCE=.78

def accepted(data):
    if not isinstance(data,dict) or data.get("text")!="luna":return False
    words=data.get("result")
    return (isinstance(words,list) and len(words)==1 and isinstance(words[0],dict)
            and words[0].get("word")=="luna" and type(words[0].get("conf")) in (float,int)
            and MIN_CONFIDENCE<=words[0]["conf"]<=1)

def command(*args):
    try:
        p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,timeout=2,env={**os.environ,"LC_ALL":"C"})
        return p.stdout.strip() if p.returncode==0 else None
    except (OSError,subprocess.SubprocessError):return None

def eligible_source():
    # Fail closed outside an active, unlocked local graphical session.
    session=command("loginctl","show-user",str(os.getuid()),"-p","Display","--value")
    if not session:return None,"waiting for graphical login"
    info=command("loginctl","show-session",session,"-p","Active","-p","LockedHint","-p","Type","-p","Remote")
    if not info:return None,"session unavailable"
    props=dict(line.split("=",1) for line in info.splitlines() if "=" in line)
    if props.get("Active")!="yes" or props.get("LockedHint")!="no" or props.get("Remote")!="no" or props.get("Type") not in ("wayland","x11"):
        return None,"session inactive or locked"
    try:
        lock=subprocess.run(["pgrep","-u",str(os.getuid()),"-x","hyprlock"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=2)
        if lock.returncode!=1:return None,"screen lock active or unknown"
    except (OSError,subprocess.SubprocessError):return None,"screen lock state unavailable"
    owner=command("gdbus","call","--session","--dest","org.freedesktop.DBus","--object-path","/org/freedesktop/DBus","--method","org.freedesktop.DBus.NameHasOwner",APP)
    if owner!="(false,)":return None,"workspace open or session bus unavailable"
    source=command("pactl","get-default-source")
    if not source or source.endswith(".monitor"):return None,"no physical microphone selected"
    if command("pactl","get-source-mute",source)!="Mute: no":return None,"microphone muted or unavailable"
    return source,"listening"

def write_state(state):
    base=Path(os.environ["XDG_RUNTIME_DIR"])/"ghostos-luna-wake"
    temp=base/"status.tmp"
    temp.write_text(json.dumps({"state":state}))
    temp.chmod(0o600);temp.replace(base/"status.json")

def stop_capture(proc):
    if proc is not None:
        if proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=1)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
        proc.stdout.close()

def main():
    from vosk import Model,KaldiRecognizer,SetLogLevel
    SetLogLevel(-1)
    # Grammar limits vocabulary. Unknown speech is not an activation.
    model=Model(sys.argv[1])
    def recognizer():
        rec=KaldiRecognizer(model,16000,json.dumps(["luna","[unk]"]))
        rec.SetWords(True)
        return rec
    def terminate(*_):raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,terminate)
    proc=None;source=None;rec=None;last_state=None;next_check=0.;cooldown=0.
    def state(value):
        nonlocal last_state
        if value!=last_state:write_state(value);last_state=value
    try:
        while True:
            now=time.monotonic()
            if now>=next_check or proc is None:
                selected,reason=eligible_source()
                if now<cooldown:selected=None;reason="activation cooldown"
                if selected!=source or (proc is not None and proc.poll() is not None):
                    stop_capture(proc);proc=None;source=None;rec=None
                if selected is None:
                    state("paused: "+reason);time.sleep(1);continue
                if proc is None:
                    rec=recognizer()
                    proc=subprocess.Popen(["parec","--device="+selected,"--raw","--format=s16le","--rate=16000","--channels=1","--client-name=Luna wake word","--latency-msec=100"],
                                          stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
                    source=selected
                    state("connecting microphone")
                next_check=now+1
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                if not sel.select(.25):continue
                chunk=os.read(proc.stdout.fileno(),3200)
            if not chunk:
                stop_capture(proc);proc=None;source=None;state("microphone unavailable");time.sleep(2);continue
            state("listening")
            if rec.AcceptWaveform(chunk) and accepted(json.loads(rec.Result())):
                # Recheck session, mute, and UI before opening anything.
                selected,_=eligible_source()
                stop_capture(proc);proc=None;source=None;rec=None
                cooldown=time.monotonic()+8
                if selected:
                    state("opening Luna")
                    command("systemctl","--user","--no-block","start",UI)
    except KeyboardInterrupt:return 0
    finally:
        stop_capture(proc)
        try:write_state("stopped")
        except OSError:pass
    return 0

if __name__=="__main__":raise SystemExit(main())
