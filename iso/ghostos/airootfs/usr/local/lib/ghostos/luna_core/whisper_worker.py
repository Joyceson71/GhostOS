"""Optional offline Whisper subprocess: bounded PCM in, screened transcript out."""
import json
import os
from pathlib import Path
import sys

def main():
    os.environ["HF_HUB_OFFLINE"]="1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"]="1"
    os.environ["TRANSFORMERS_OFFLINE"]="1"
    import numpy as np
    from faster_whisper import WhisperModel
    model=Path(sys.argv[1])
    if not all((model/name).is_file() for name in ("model.bin","config.json","tokenizer.json")):
        raise ValueError("Local Whisper model incomplete")
    raw=sys.stdin.buffer.read(480001)
    if not raw or len(raw)>480000 or len(raw)%2:raise ValueError("Invalid PCM")
    audio=np.frombuffer(raw,dtype="<i2").astype(np.float32)/32768.
    audio-=audio.mean()
    peak=float(np.max(np.abs(audio)))
    if peak<.001:
        print(json.dumps({"text":"","confidence_ok":False}));return
    # Quiet microphones benefit from bounded gain, without changing mixer settings.
    audio*=min(12.,.85/peak)
    model=WhisperModel(str(model),device="cpu",compute_type="int8",cpu_threads=2,num_workers=1,local_files_only=True)
    segments,_=model.transcribe(audio,language="en",beam_size=1,best_of=1,
        condition_on_previous_text=False,vad_filter=True,
        vad_parameters={"min_speech_duration_ms":120,"min_silence_duration_ms":350,"speech_pad_ms":250},
        no_speech_threshold=.6,log_prob_threshold=-1.)
    parts=[s for s in segments if s.no_speech_prob<.6 and s.avg_logprob>=-1.]
    print(json.dumps({"text":" ".join(" ".join(s.text for s in parts).split())[:4000],"confidence_ok":bool(parts)}))

if __name__=="__main__":main()
