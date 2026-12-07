"""Bounded offline speech. No microphone, network, shell, or persistent audio."""
import shutil
import subprocess
import threading

VOICES={"en-us+f3":"US English · female","en-gb+f3":"UK English · female","en-us+f4":"US English · alternate female"}
def speech_args(voice="en-us+f3",rate=165):
    if voice not in VOICES or type(rate) is not int or not 120<=rate<=220:
        raise ValueError("Invalid voice or speaking rate")
    return ["espeak-ng","-v",voice,"-s",str(rate),"--stdin","--stdout"]

def speech_text(text):
    if not isinstance(text,str):raise ValueError("Speech requires text")
    text=" ".join("".join(c if c.isprintable() else " " for c in text).split())[:1200]
    if not text:raise ValueError("Nothing to speak")
    return text

def available():
    return bool(shutil.which("espeak-ng") and shutil.which("paplay"))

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
        finally:
            with self.lock:self.proc=None
    def speak(self,text,voice="en-us+f3",rate=165):
        if not available():raise ValueError("Install espeak-ng and PulseAudio playback tools")
        audio=self.run(speech_args(voice,rate),speech_text(text).encode(),12)
        if not audio.startswith(b"RIFF") or len(audio)>12*1024*1024:raise ValueError("Invalid speech audio")
        self.run(["paplay","--client-name=Luna"],audio,100)
