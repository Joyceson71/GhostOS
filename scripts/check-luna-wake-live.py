#!/usr/bin/env python3
"""Optional offline synthetic speech regression. No microphone or playback."""
import json
import subprocess
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"lib/ghostos"))
from luna_core import wake_worker as w,stt
from vosk import Model,KaldiRecognizer,SetLogLevel

def main():
    SetLogLevel(-1)
    model=Model(str(stt.paths()[1]))
    def recognizer():
        full=KaldiRecognizer(model,16000)
        narrow=KaldiRecognizer(model,16000,json.dumps(["luna","hey luna","[unk]"]))
        full.SetWords(True);narrow.SetWords(True)
        return full,narrow
    for phrase,accent,expected in (("Hey Luna","en-us",True),("Hey Luna","en-in",True),
        ("blue moon","en-us",False),("open Firefox","en-in",False),("","en-us",False)):
        if phrase:
            wav=subprocess.check_output(["espeak-ng","-v",accent,"-s","145","--stdout",phrase],timeout=20)
            raw=subprocess.check_output(["ffmpeg","-nostdin","-loglevel","error","-i","pipe:0","-ar","16000","-ac","1","-f","s16le","pipe:1"],input=wav,timeout=30)
        else:raw=bytes(32000)
        pcm=bytes(32000)+raw+bytes(64000)
        if len(pcm)>320000:raise AssertionError("Unexpected fixture length")
        decoder=w.WakeDecoder(recognizer);detected=False;decoded=0
        for i in range(0,len(pcm),3200):
            frame=pcm[i:i+3200]
            count,hit,_,_=decoder.feed(frame,w.level_db(frame));decoded+=count;detected|=hit
        print(json.dumps({"phrase":phrase or "silence","accent":accent,"detected":detected,"expected":expected,"decoded_frames":decoded}),flush=True)
        assert detected==expected
        if not phrase:assert decoded==0
    print("Synthetic Vosk wake regression passed. Live microphone, Whisper and desktop activation not exercised.")
if __name__=="__main__":main()
