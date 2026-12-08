#!/usr/bin/env python3
"""Explicit local performance audit; synthetic prompts/audio, no saved chat."""
import io
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import wave
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"lib/ghostos"))
from luna_core import system_info,service,stt,voice
from luna_core.provider import Ollama,Settings,BackendError

def available():
    return system_info.memory(system_info.read(Path("/proc/meminfo")))["available_mib"]

def audit():
    backend=Ollama()
    models=service.ensure_backend(backend)
    if not models:raise ValueError("Install an eligible local model first")
    model=models[0][0]
    observations=[];stop=threading.Event()
    def monitor():
        while not stop.is_set():
            value=available()
            if value is not None:observations.append(value)
            stop.wait(.2)
    thread=threading.Thread(target=monitor,daemon=True)
    baseline=available();thread.start()
    result={"model":model,"baseline_available_mib":baseline,"inference":[]}
    try:
        for name,prompt,reason,keep in (
                ("first","Reply with only: ready",False,30),
                ("warm_1","Reply with only: ready",False,30),
                ("warm_2","Reply with only: ready",False,30),
                ("reason","Every A is B. No B is C. Can an A be C? Reply yes or no only.",True,0)):
            metrics={};start=time.monotonic()
            try:
                settings=Settings(model=model,context=2048,predict=512 if reason else 32,
                                  timeout=45,temperature=0,keep_alive=keep,reasoning=reason)
                chunks=list(backend.stream(settings,prompt,metrics=metrics))
                answer="".join(chunks).strip()
                row={"case":name,"status":"completed" if answer and metrics.get("done_reason")!="length" else "incomplete",
                     "expected_match":answer.casefold().rstrip(".")==("no" if reason else "ready"),**metrics}
            except (ValueError,BackendError,OSError) as exc:
                row={"case":name,"status":"failed","error":str(exc)}
            row["elapsed_seconds"]=round(time.monotonic()-start,3)
            result["inference"].append(row)
            print(name+": "+row["status"],file=sys.stderr,flush=True)
        fast=[r["first_text_seconds"] for r in result["inference"][1:3] if r.get("first_text_seconds") is not None]
        result["warm_first_text_median_seconds"]=round(statistics.median(fast),3) if fast else None
        if all(stt.status()[k] for k in ("engine_present","model_present")) and shutil.which("espeak-ng") and shutil.which("ffmpeg"):
            with tempfile.TemporaryDirectory() as tmp:
                source=Path(tmp)/"source.wav";fixture=Path(tmp)/"fixture.wav"
                subprocess.run(["espeak-ng","-v","en-us","-s","145","-w",str(source),"The system is ready."],check=True,timeout=10)
                subprocess.run(["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-i",str(source),"-ac","1","-ar","16000","-c:a","pcm_s16le",str(fixture)],check=True,timeout=10)
                start=time.monotonic()
                try:
                    pcm=stt.wav_pcm(fixture);text=stt.Listener().transcribe(pcm)
                    result["recognition"]={"status":"completed","seconds":round(time.monotonic()-start,3),
                        "audio_seconds":round(len(pcm)/32000,3),"transcript":text,"exact_match":text.casefold()=="the system is ready"}
                except (ValueError,OSError) as exc:result["recognition"]={"status":"failed","error":str(exc)}
        else:result["recognition"]={"status":"unavailable"}
        start=time.monotonic()
        try:
            audio,selected=voice.Speech().synthesize("Hello, I am Luna. Your local GhostOS assistant.")
            with wave.open(io.BytesIO(audio),"rb") as wav:
                duration=len(wav.readframes(1000000))/(wav.getframerate()*wav.getsampwidth()*wav.getnchannels())
            result["synthesis"]={"status":"completed","seconds":round(time.monotonic()-start,3),
                                 "audio_seconds":round(duration,3),"voice":selected}
        except (ValueError,OSError) as exc:result["synthesis"]={"status":"failed","error":str(exc)}
    finally:
        stop.set();thread.join(timeout=1)
    result["minimum_sampled_available_mib"]=min(observations) if observations else None
    result["final_available_mib"]=available()
    result["note"]="System-wide available RAM includes other workloads; 200 ms samples may miss peaks. First model request is not necessarily cold. Reasoning uses a separate token budget. Synthetic speech is not a real microphone test. No audio played, no chat saved. Explicit audit may change temporary Ollama model residency."
    return result

if __name__=="__main__":
    try:print(json.dumps(audit(),indent=2))
    except (OSError,ValueError,BackendError,subprocess.SubprocessError) as exc:raise SystemExit(str(exc))
