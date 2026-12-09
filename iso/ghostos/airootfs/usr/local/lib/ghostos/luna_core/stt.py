"""Explicit, bounded offline transcription. Audio never enters chat storage."""
import io
import array
import math
import json
import os
from pathlib import Path
import selectors
import shutil
import stat
import subprocess
import threading
import time
import wave

RATE=16000
MAX_SECONDS=15
MAX_PCM=RATE*2*MAX_SECONDS
MODEL="vosk-model-small-en-us-0.15"

def paths():
    base=Path(os.environ.get("XDG_DATA_HOME") or Path.home()/".local/share")/"ghostos/luna/stt"
    return base/"venv/bin/python",base/MODEL

def whisper_paths():
    base=paths()[1].parent
    return base/"whisper-venv/bin/python",base/"whisper-base.en"

def whisper_available():
    python,model=whisper_paths()
    return python.is_file() and all((model/name).is_file() for name in ("model.bin","config.json","tokenizer.json"))

def status():
    python,model=paths()
    return {"engine_present":python.is_file(),"model_present":model.is_dir(),
            "capture_tool":bool(shutil.which("parec")),
            "language":"English","max_seconds":MAX_SECONDS,"whisper_present":whisper_available(),
            "transcription_engine":"whisper-base.en" if whisper_available() else "vosk",
            "note":"Presence check only; no microphone accessed."}

def validate_seconds(seconds):
    if type(seconds) is not int or not 1<=seconds<=MAX_SECONDS:
        raise ValueError("Record for 1–15 seconds")
    return seconds

def wav_pcm(path):
    path=Path(path).expanduser()
    if path.suffix.lower()!=".wav":raise ValueError("Select a PCM WAV file")
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as stream:
        st=os.fstat(stream.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_size>MAX_PCM+65536:
            raise ValueError("Use a small regular user-owned WAV")
        raw=stream.read(MAX_PCM+65537)
    if len(raw)>MAX_PCM+65536:raise ValueError("WAV exceeds limit")
    try:
        with wave.open(io.BytesIO(raw),"rb") as wav:
            if (wav.getnchannels(),wav.getsampwidth(),wav.getframerate(),wav.getcomptype())!=(1,2,RATE,"NONE"):
                raise ValueError("WAV must be mono, 16-bit PCM, 16000 Hz")
            frames=wav.getnframes()
            if not 1<=frames<=RATE*MAX_SECONDS:raise ValueError("WAV duration exceeds limit")
            audio=wav.readframes(frames)
            if len(audio)!=frames*2:raise ValueError("Incomplete WAV")
            return audio
    except (wave.Error,EOFError) as exc:raise ValueError("Invalid WAV") from exc

def capture_args(channel="mono"):
    if channel not in ("mono","left","right"):raise ValueError("Invalid microphone channel")
    args=["parec","--device=@DEFAULT_SOURCE@","--raw","--format=s16le","--rate=16000","--channels=1","--client-name=Luna microphone","--latency-msec=100"]
    if channel!="mono":args+=["--channel-map=front-"+channel,"--no-remix"]
    return args

def audio_levels(audio):
    samples=array.array("h");samples.frombytes(audio)
    if not samples:return {"samples":0,"rms_dbfs":None,"peak_dbfs":None}
    mean=sum(samples)/len(samples)
    rms=math.sqrt(sum((v-mean)**2 for v in samples)/len(samples))
    peak=max(abs(v-mean) for v in samples)
    def db(value):return round(max(-96,20*math.log10(max(.5,value)/32768)),1)
    return {"samples":len(samples),"rms_dbfs":db(rms),"peak_dbfs":db(peak),
            "clipped_samples":sum(abs(v)>=32760 for v in samples)}

def mic_check(channel,seconds,playback=False):
    """Explicit local capture, optional playback, no audio files."""
    from . import wake
    was_active=wake.status()["service"]=="active"
    if was_active:
        stopped=wake.systemctl("stop",wake.UNIT)
        if stopped.returncode:raise ValueError("Could not pause wake service")
    try:
        listener=Listener(channel)
        print("Stay quiet for two seconds...",file=__import__("sys").stderr,flush=True)
        quiet=listener.record(2)
        print("Speak clearly into the selected laptop microphone now...",file=__import__("sys").stderr,flush=True)
        speech=listener.record(seconds)
        result={"channel":channel,"quiet":audio_levels(quiet),"speech":audio_levels(speech)}
        result["rms_increase_db"]=round(result["speech"]["rms_dbfs"]-result["quiet"]["rms_dbfs"],1)
        if playback:
            print("Playing the captured audio locally. No recording is saved.",file=__import__("sys").stderr,flush=True)
            p=subprocess.run(["paplay","--raw","--format=s16le","--rate=16000","--channels=1"],input=speech,timeout=seconds+5)
            if p.returncode:raise ValueError("Microphone playback failed")
        try:result["transcript"]=listener.transcribe(speech)
        except ValueError as exc:result["transcript_error"]=str(exc)
        return result
    finally:
        if was_active:wake.systemctl("start",wake.UNIT)

class Listener:
    def __init__(self,channel="mono"):
        self.channel=channel;self.source=None;self.guard=None
        self.lock=threading.Lock();self.cancelled=False;self.proc=None
    def cancel(self):
        with self.lock:
            self.cancelled=True
            if self.proc is not None and self.proc.poll() is None:self.proc.terminate()
    def check(self):
        if self.cancelled:raise ValueError("Listening cancelled")
    def start(self,args,**kw):
        with self.lock:
            self.check()
            self.proc=subprocess.Popen(args,**kw)
            return self.proc
    def stop(self,proc):
        with self.lock:
            if proc.poll() is None:proc.terminate()
        try:proc.wait(timeout=1)
        except subprocess.TimeoutExpired:proc.kill();proc.wait()
        with self.lock:
            if self.proc is proc:self.proc=None
    def record(self,seconds=5):
        seconds=validate_seconds(seconds)
        python,model=paths()
        if not python.is_file() or not model.is_dir():raise ValueError("Offline Vosk engine/model missing; run luna stt-status")
        if not shutil.which("parec"):raise ValueError("Microphone capture requires parec")
        args=capture_args(self.channel)
        if self.source:
            if not isinstance(self.source,str) or not self.source.startswith(("alsa_input.","bluez_input.","bluez_source.")) or self.source.endswith(".monitor"):
                raise ValueError("Unsupported physical microphone source")
            args[1]="--device="+self.source
        if self.guard:self.guard()
        proc=self.start(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        data=bytearray();limit=seconds*RATE*2;deadline=time.monotonic()+seconds+2;next_guard=time.monotonic()+1
        try:
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                while len(data)<limit:
                    self.check()
                    if self.guard and time.monotonic()>=next_guard:
                        self.guard();next_guard=time.monotonic()+1
                    remaining=deadline-time.monotonic()
                    if remaining<=0:break
                    if not sel.select(min(.2,remaining)):continue
                    chunk=os.read(proc.stdout.fileno(),min(8192,limit-len(data)))
                    if not chunk:break
                    data.extend(chunk)
            self.check()
            if self.guard:self.guard()
            if len(data)<RATE or len(data)%2:raise ValueError("Microphone did not provide sufficient PCM audio")
            return bytes(data)
        finally:self.stop(proc);proc.stdout.close()
    def transcribe(self,audio):
        self.check()
        if not isinstance(audio,bytes) or not 0<len(audio)<=MAX_PCM or len(audio)%2:
            raise ValueError("Invalid PCM audio")
        python,model=paths()
        if not python.is_file() or not model.is_dir():raise ValueError("Offline Vosk engine/model missing; run luna stt-status")
        worker=Path(__file__).with_name("stt_worker.py")
        if whisper_available():
            python,model=whisper_paths()
            worker=Path(__file__).with_name("whisper_worker.py")
        proc=self.start([str(python),"-I",str(worker),str(model)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        try:
            output,_=proc.communicate(audio,timeout=30)
            self.check()
            if proc.returncode or len(output)>65536:raise ValueError("Offline transcription failed")
            try:text=json.loads(output)["text"]
            except (ValueError,KeyError,TypeError) as exc:raise ValueError("Invalid transcription response") from exc
            if not isinstance(text,str):raise ValueError("Invalid transcription text")
            text=" ".join("".join(c if c.isprintable() else " " for c in text).split())[:4000]
            if not text:raise ValueError("No speech recognized")
            return text
        except subprocess.TimeoutExpired:raise ValueError("Offline transcription timed out")
        finally:self.stop(proc)
    def listen(self,seconds=5):
        audio=self.record(seconds)
        if self.guard:self.guard()
        text=self.transcribe(audio)
        if self.guard:self.guard()
        return text
