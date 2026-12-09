"""Offline wake-word worker; microphone frames and recognition results stay in RAM."""
import json
import array
from collections import deque
import math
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

def accepted(data,minimum=MIN_CONFIDENCE,phrases=("luna","hey luna")):
    if not isinstance(data,dict) or data.get("text") not in phrases:return False
    words=data.get("result")
    phrase=data["text"].split()
    return (isinstance(words,list) and len(words)==len(phrase)
            and all(isinstance(w,dict) and w.get("word")==word
                    and type(w.get("conf")) in (float,int) and minimum<=w["conf"]<=1
                    for w,word in zip(words,phrase)))

def confirmed(full,narrow):
    # Agree on the phrase when possible; permit common full-vocabulary
    # spelling variants only with a matching constrained result.
    if accepted(full) or (accepted(narrow) and narrow["text"]=="hey luna"):return True
    if not accepted(narrow,.78,("luna",)):return False
    return accepted(full,.40,("luna","lunar","loona","louna"))

def level_db(pcm):
    samples=array.array("h");samples.frombytes(pcm[:len(pcm)//2*2])
    if not samples:return -96.
    rms=math.sqrt(sum(v*v for v in samples)/len(samples))
    return round(max(-96.,20*math.log10(max(.5,rms)/32768)),1)

class Endpoint:
    """Adaptive, bounded utterance endpoint. Do not persist PCM or transcripts."""
    def __init__(self):
        self.floor=None;self.voiced=0.;self.quiet=0.;self.duration=0.
    def feed(self,db,seconds):
        seconds=max(0.,min(.2,seconds))
        if self.floor is None:self.floor=min(db,-40.)
        threshold=max(-57.,min(-24.,self.floor+5.))
        if db>=threshold:
            self.voiced+=seconds;self.quiet=0.
        else:
            self.quiet+=seconds
            if self.voiced==0.:self.floor=.95*self.floor+.05*db
        if self.voiced>0.:self.duration+=seconds
        return self.voiced>=.18 and self.quiet>=.65 or self.duration>=4.
    def reset(self):
        self.voiced=0.;self.quiet=0.;self.duration=0.

class SpeechGate:
    """Adaptive energy gate with pre-roll; never stores audio outside RAM."""
    def __init__(self):
        self.floor=None;self.buffer=deque(maxlen=5);self.above=0.;self.active=False
        self.quiet=0.;self.duration=0.;self.calibration=0.
    def feed(self,pcm,db):
        seconds=min(.2,len(pcm)/32000)
        if self.active:
            self.duration+=seconds
            threshold=max(-57.,min(-24.,self.floor+4.))
            self.quiet=self.quiet+seconds if db<threshold else 0.
            return [pcm],self.quiet>=.7 or self.duration>=4.
        self.buffer.append(pcm)
        if self.floor is None:self.floor=db
        if self.calibration<.6:
            self.calibration+=seconds;self.floor=.8*self.floor+.2*db
            return [],False
        threshold=max(-57.,min(-24.,self.floor+6.))
        if db>=threshold:
            self.above+=seconds
        else:
            self.above=0.;self.floor=.97*self.floor+.03*db
        if self.above<.12:return [],False
        self.active=True;self.duration=self.above;self.quiet=0.
        chunks=list(self.buffer);self.buffer.clear()
        return chunks,False
    def reset(self):
        self.active=False;self.above=0.;self.quiet=0.;self.duration=0.;self.buffer.clear()

class WakeDecoder:
    """One capture stream, with gated decoding and bounded utterance pre-roll."""
    def __init__(self,recognizer):
        self.recognizer=recognizer;self.gate=SpeechGate();self.rec=None
        self.audio=deque(maxlen=50)
    def feed(self,chunk,db):
        frames,ended=self.gate.feed(chunk,db)
        if not frames:return 0,False,False,b""
        if self.rec is None:
            self.rec=self.recognizer();self.audio.clear()
        full,narrow=self.rec
        detected=False;full_result={};narrow_result={};decoded=0
        for frame in frames:
            self.audio.append(frame);decoded+=1
            if full.AcceptWaveform(frame):full_result=json.loads(full.Result())
            if narrow.AcceptWaveform(frame):narrow_result=json.loads(narrow.Result())
            if confirmed(full_result,narrow_result):
                detected=True;break
        if ended and not detected:
            detected=confirmed(json.loads(full.FinalResult()),json.loads(narrow.FinalResult())) or confirmed(full_result,narrow_result)
        # Only the caller can approve the bounded offline fallback. A reset or
        # completed utterance discards its in-memory audio immediately.
        pcm=b""
        if ended or detected:
            if ended and not detected:pcm=b"".join(self.audio)[-160000:]
            self.audio.clear();self.rec=None;self.gate.reset()
        return decoded,detected,ended,pcm

CAPTURE_STALL_SECONDS=4.

def capture_stalled(last_audio,now):
    return now-last_audio>=CAPTURE_STALL_SECONDS

def whisper_phrase(data):
    if not isinstance(data,dict) or data.get("confidence_ok") is not True:return False
    text=data.get("text")
    if not isinstance(text,str):return False
    return text.casefold().strip().strip(".,!?").strip() in ("luna","hey luna")

def whisper_check(pcm,model_path):
    # Only a bounded, energy-gated utterance, not a continuous second listener.
    base=Path(model_path).parent
    python=base/"whisper-venv/bin/python";model=base/"whisper-base.en"
    if not python.is_file() or not all((model/name).is_file() for name in ("model.bin","config.json","tokenizer.json")):return None
    if not 16000<=len(pcm)<=160000:return False
    worker=Path(__file__).with_name("whisper_worker.py")
    try:
        result=subprocess.run([str(python),"-I",str(worker),str(model)],input=pcm,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=12)
        if result.returncode or len(result.stdout)>16384:return None
        return whisper_phrase(json.loads(result.stdout))
    except (OSError,ValueError,subprocess.SubprocessError):return None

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

def local_session():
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
    return session,"active local session"

def eligible_source(foreground=False):
    session,reason=local_session()
    if not session:return None,reason
    if not foreground:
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

def write_state(state,diagnostics=None):
    base=Path(os.environ["XDG_RUNTIME_DIR"])/"ghostos-luna-wake"
    temp=base/"status.tmp"
    temp.write_text(json.dumps({"state":state,"heartbeat_monotonic":time.monotonic(),**(diagnostics or {})}))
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
    proc=None;source=None;decoder=None;last_state=None;next_check=0.;cooldown=0.;last_audio=0.
    next_whisper=0.;diagnostics={"capture_restarts":0,"decoded_frames":0,"gated_frames":0,"whisper_checks":0,"frames":0,"utterances":0,"detections":0,"activation_requests":0,"last_event":"starting","input_dbfs":None,"peak_dbfs":None};last_write=0.
    def state(value):
        nonlocal last_state,last_write
        now=time.monotonic()
        if value!=last_state or now-last_write>=1:
            write_state(value,diagnostics);last_state=value;last_write=now
    try:
        while True:
            now=time.monotonic()
            if now>=next_check or proc is None:
                selected,reason=eligible_source()
                if now<cooldown:selected=None;reason="activation cooldown"
                if selected!=source or (proc is not None and proc.poll() is not None):
                    stop_capture(proc);proc=None;source=None;decoder=None
                if selected is None:
                    decoder=None
                    state("paused: "+reason);time.sleep(1);continue
                if proc is None:
                    decoder=WakeDecoder(recognizer)
                    proc=subprocess.Popen(["parec","--device="+selected,"--raw","--format=s16le","--rate=16000","--channels=1","--client-name=Luna wake word","--latency-msec=100"],
                                          stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
                    source=selected;last_audio=time.monotonic()
                    state("connecting microphone")
                next_check=now+1
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                if not sel.select(.25):
                    if capture_stalled(last_audio,time.monotonic()):
                        stop_capture(proc);proc=None;source=None;decoder=None
                        diagnostics["capture_restarts"]+=1;diagnostics["last_event"]="capture stalled"
                        state("microphone stalled; retrying");time.sleep(2)
                    else:state("waiting for microphone frames")
                    continue
                chunk=os.read(proc.stdout.fileno(),3200)
            if not chunk:
                stop_capture(proc);proc=None;source=None;decoder=None;diagnostics["capture_restarts"]+=1;diagnostics["last_event"]="capture ended";state("microphone unavailable");time.sleep(2);continue
            last_audio=time.monotonic();db=level_db(chunk)
            diagnostics["frames"]+=1;diagnostics["input_dbfs"]=db
            diagnostics["peak_dbfs"]=max(db,diagnostics["peak_dbfs"] if diagnostics["peak_dbfs"] is not None else -96.)
            state("listening")
            decoded,detected,ended,pcm=decoder.feed(chunk,db)
            diagnostics["decoded_frames"]+=decoded
            if not decoded:
                diagnostics["gated_frames"]+=1
                continue
            if ended or detected:
                diagnostics["utterances"]+=1
                diagnostics["last_event"]="wake recognized" if detected else "speech rejected"
                if not detected and time.monotonic()>=next_whisper:
                    selected,_=eligible_source()
                    if selected==source:
                        next_whisper=time.monotonic()+10
                        diagnostics["whisper_checks"]+=1
                        state("verifying speech locally")
                        stop_capture(proc);proc=None;decoder=None
                        checked=whisper_check(pcm,sys.argv[1])
                        detected=checked is True
                        diagnostics["last_event"]="whisper confirmed" if detected else "whisper rejected" if checked is False else "whisper unavailable"
                pcm=b""
            if detected:
                diagnostics["detections"]+=1
                # Recheck session, mute, and UI before opening anything.
                source_at_detection=source
                selected,_=eligible_source()
                stop_capture(proc);proc=None;source=None;decoder=None
                cooldown=time.monotonic()+8
                if selected and selected==source_at_detection:
                    state("opening Luna")
                    if activate_ui():
                        diagnostics["activation_requests"]+=1;diagnostics["last_event"]="activation requested"
                    else:diagnostics["last_event"]="activation failed";state("activation failed")
    except KeyboardInterrupt:return 0
    finally:
        stop_capture(proc)
        try:write_state("stopped")
        except OSError:pass
    return 0

if __name__=="__main__":raise SystemExit(main())
