"""Offline wake-word worker; microphone frames and recognition results stay in RAM."""
import json
import re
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
    if not isinstance(data,dict) or data.get("text") not in ("luna","hey luna"):return False
    words=data.get("result")
    phrase=data["text"].split()
    return (isinstance(words,list) and len(words)==len(phrase)
            and all(isinstance(w,dict) and w.get("word")==word
                    and type(w.get("conf")) in (float,int) and MIN_CONFIDENCE<=w["conf"]<=1
                    for w,word in zip(words,phrase)))

def confirmed(full,narrow):
    # Full vocabulary is needed for the standalone word: constrained recognition
    # alone can turn unrelated phrases (e.g. blue moon) into "luna".
    return accepted(full) or (accepted(narrow) and narrow["text"]=="hey luna")

def ui_owner():
    return command("gdbus","call","--session","--dest","org.freedesktop.DBus","--object-path","/org/freedesktop/DBus","--method","org.freedesktop.DBus.NameHasOwner",APP)

def ui_window():
    raw=command("hyprctl","clients","-j")
    try:rows=json.loads(raw)
    except (ValueError,TypeError):return None
    if not isinstance(rows,list):return None
    matches=[w for w in rows if isinstance(w,dict) and w.get("class")=="luna" and w.get("title")=="GhostLuna" and w.get("mapped") is True and re.fullmatch(r"0x[0-9a-fA-F]+",str(w.get("address","")))]
    return matches[0] if len(matches)==1 else None

def busy_marker():
    base=os.environ.get("XDG_RUNTIME_DIR")
    return bool(base and (Path(base)/"ghostos-luna-ui.busy").exists())

def activate_ui():
    owner=ui_owner()
    if owner=="(false,)":
        return command("systemctl","--user","--no-block","start",UI) is not None
    if owner!="(true,)" or busy_marker():return False
    window=ui_window()
    if not window:return False
    address=window["address"]
    if not re.fullmatch(r"0x[0-9a-fA-F]{1,32}",address):return False
    code='local w=hl.get_window("address:'+address+'"); if w then hl.dispatch(hl.dsp.focus({window=w})) end'
    if command("hyprctl","eval",code) is None:return False
    for _ in range(5):
        try:active=json.loads(command("hyprctl","activewindow","-j"))
        except (ValueError,TypeError):active={}
        if isinstance(active,dict) and active.get("address")==address:break
        time.sleep(.1)
    else:return False
    # Existing instance: send the fixed local GApplication action, not a prompt.
    return command("gdbus","call","--session","--dest",APP,"--object-path","/org/ghostos/LunaWorkspace","--method","org.gtk.Actions.Activate","wake","[]","{}")=="()"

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
    owner=ui_owner()
    if owner not in ("(true,)","(false,)"):return None,"session bus unavailable"
    if owner=="(true,)":
        if busy_marker():return None,"workspace busy"
        window=ui_window()
        active=command("hyprctl","activewindow","-j")
        try:active=json.loads(active)
        except (ValueError,TypeError):return None,"window state unavailable"
        if not window or not isinstance(active,dict) or active.get("address")==window["address"]:return None,"workspace in foreground"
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
        narrow=KaldiRecognizer(model,16000,json.dumps(["luna","hey luna","[unk]"]))
        full=KaldiRecognizer(model,16000)
        narrow.SetWords(True);full.SetWords(True)
        return full,narrow
    def terminate(*_):raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,terminate)
    proc=None;source=None;rec=None;last_state=None;next_check=0.;cooldown=0.;reset_at=0.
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
                    rec=recognizer();reset_at=time.monotonic()+30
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
            if time.monotonic()>=reset_at:
                rec=recognizer();reset_at=time.monotonic()+30
            full,narrow=rec
            full_result=json.loads(full.Result()) if full.AcceptWaveform(chunk) else {}
            narrow_result=json.loads(narrow.Result()) if narrow.AcceptWaveform(chunk) else {}
            if confirmed(full_result,narrow_result):
                # Recheck session, mute, and UI before opening anything.
                source_at_detection=source
                selected,_=eligible_source()
                stop_capture(proc);proc=None;source=None;rec=None
                cooldown=time.monotonic()+8
                if selected and selected==source_at_detection:
                    state("opening Luna")
                    if not activate_ui():state("activation failed")
    except KeyboardInterrupt:return 0
    finally:
        stop_capture(proc)
        try:write_state("stopped")
        except OSError:pass
    return 0

if __name__=="__main__":raise SystemExit(main())
