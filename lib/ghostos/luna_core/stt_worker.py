"""Private subprocess entry point: local Vosk model and bounded PCM input."""
import json
from pathlib import Path
import sys

def main():
    from vosk import Model,KaldiRecognizer,SetLogLevel
    model=Path(sys.argv[1])
    if not model.is_dir():raise ValueError("Local speech model missing")
    audio=sys.stdin.buffer.read(480001)
    if not audio or len(audio)>480000 or len(audio)%2:raise ValueError("Invalid PCM audio")
    SetLogLevel(-1)
    recognizer=KaldiRecognizer(Model(str(model)),16000)
    parts=[]
    for offset in range(0,len(audio),8000):
        if recognizer.AcceptWaveform(audio[offset:offset+8000]):
            parts.append(json.loads(recognizer.Result()).get("text",""))
    parts.append(json.loads(recognizer.FinalResult()).get("text",""))
    print(json.dumps({"text":" ".join(" ".join(parts).split())[:4000]}))

if __name__=="__main__":main()
