"""Bounded offline speech. No microphone, network, shell, or persistent audio."""
import shutil
import os
from pathlib import Path
import io
import wave
import subprocess
import threading

DEFAULT="auto"
NEURAL="piper-amy"
ESPEAK={"en-us+f3":"US English · female","en-gb+f3":"UK English · female","en-us+f4":"US English · alternate female"}
VOICES={DEFAULT:"Automatic · neural when installed",NEURAL:"Amy · US English neural",**ESPEAK}
def neural_paths():
    base=Path(os.environ.get("XDG_DATA_HOME") or Path.home()/".local/share")/"ghostos/luna/tts"
    return base/"venv/bin/python",base/"en_US-amy-medium.onnx"

def neural_available():
    python,model=neural_paths()
    return python.is_file() and model.is_file() and model.with_suffix(".onnx.json").is_file()

def choose_voice(name):
    if name not in VOICES:raise ValueError("Unknown voice")
    return (NEURAL if neural_available() else "en-us+f3") if name==DEFAULT else name

def status():
    return {"neural_files_present":neural_available(),"espeak_present":bool(shutil.which("espeak-ng")),
            "playback_present":bool(shutil.which("paplay")),"automatic_voice":choose_voice(DEFAULT),
            "note":"Presence check only; no audio played."}

def speech_args(voice="en-us+f3",rate=165):
    if voice not in ESPEAK or type(rate) is not int or not 120<=rate<=220:
        raise ValueError("Invalid voice or speaking rate")
    return ["espeak-ng","-v",voice,"-s",str(rate),"--stdin","--stdout"]

def speech_text(text):
    if not isinstance(text,str):raise ValueError("Speech requires text")
    text=" ".join("".join(c if c.isprintable() else " " for c in text).split())[:1200]
    if not text:raise ValueError("Nothing to speak")
    return text

def available():
    return bool((neural_available() or shutil.which("espeak-ng")) and shutil.which("paplay"))

class Speech:
    def __init__(self):
        self.lock=threading.Lock();self.stopped=False;self.proc=None
    def cancel(self):
        with self.lock:
            self.stopped=True
            if self.proc and self.proc.poll() is None:self.proc.terminate()
    def run(self,argv,data,timeout):
        with self.lock:
            if self.stopped:raise ValueError("Speech stopped")
            proc=subprocess.Popen(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            self.proc=proc
        try:
            output,_=proc.communicate(data,timeout=timeout)
            if self.stopped:raise ValueError("Speech stopped")
            if proc.returncode:raise ValueError("Offline speech engine or audio playback failed")
            return output
        except subprocess.TimeoutExpired:
            proc.kill();proc.communicate();raise ValueError("Speech time limit exceeded")
        except BaseException:
            if proc.poll() is None:
                proc.kill();proc.communicate()
            raise
        finally:
            with self.lock:self.proc=None
    def synthesize(self,text,voice=DEFAULT,rate=165):
        if type(rate) is not int or not 120<=rate<=220:raise ValueError("Invalid speaking rate")
        selected=choose_voice(voice)
        data=speech_text(text).encode()
        if selected==NEURAL:
            if not neural_available():raise ValueError("Install optional local Piper engine and Amy model")
            python,model=neural_paths()
            worker=Path(__file__).with_name("tts_worker.py")
            audio=self.run([str(python),"-I",str(worker),str(model),str(rate)],data,45)
        else:
            if not shutil.which("espeak-ng"):raise ValueError("Install espeak-ng")
            audio=self.run(speech_args(selected,rate),data,12)
        if not audio.startswith(b"RIFF") or len(audio)>12*1024*1024:raise ValueError("Invalid speech audio")
        try:
            with wave.open(io.BytesIO(audio),"rb") as wav:
                if wav.getnchannels()!=1 or wav.getsampwidth()!=2 or not 8000<=wav.getframerate()<=48000 or wav.getnframes()==0:
                    raise ValueError("Unsupported speech audio format")
        except (wave.Error,EOFError) as exc:raise ValueError("Invalid speech WAV") from exc
        return audio,selected
    def speak(self,text,voice=DEFAULT,rate=165):
        if not shutil.which("paplay"):raise ValueError("Install PulseAudio playback tools")
        audio,selected=self.synthesize(text,voice,rate)
        self.run(["paplay","--client-name=Luna"],audio,100)
        return selected
