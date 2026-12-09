"""Local dependency and installation diagnostics; never starts or installs software."""
import shutil
import sqlite3
import subprocess
import sys
from . import recovery,service,stt,voice
from .provider import Ollama,BackendError

def probe(python,module,distribution):
    if not python.is_file():return {"status":"missing"}
    code="import importlib,importlib.metadata; importlib.import_module("+repr(module)+"); print(importlib.metadata.version("+repr(distribution)+"))"
    try:
        run=subprocess.run([str(python),"-I","-c",code],capture_output=True,text=True,timeout=10)
        return {"status":"imported","version":run.stdout.strip()[:80]} if run.returncode==0 else {"status":"import_failed"}
    except (OSError,subprocess.SubprocessError):return {"status":"unavailable"}

def collect():
    tools={name:bool(shutil.which(name)) for name in ("ollama","git","bwrap","hyprctl","xdg-open","parec","paplay","espeak-ng","luna-browser-host")}
    try:memory=recovery.verify(recovery.data_root()/"memory.sqlite3")
    except FileNotFoundError:memory={"status":"missing"}
    except (ValueError,OSError,sqlite3.Error):memory={"status":"failed"}
    try:backend={"status":"reachable","eligible_models":len(Ollama().models())}
    except BackendError:backend={"status":"unreachable" if tools["ollama"] else "command_missing","eligible_models":None,"note":"A stopped backend is expected during idle use. Start explicitly for inference."}
    try:startup=service.startup("status")
    except (OSError,ValueError,subprocess.SubprocessError):startup={"state":"unavailable"}
    try:daemon=service.request("status")
    except (OSError,ValueError):daemon={"service":"unavailable"}
    stt_python,_=stt.paths();tts_python,_=voice.neural_paths();whisper_python,_=stt.whisper_paths()
    try:
        import gi
        gi.require_version("Gtk","3.0")
        from gi.repository import Gtk
        gtk=Gtk.MAJOR_VERSION==3
    except (ImportError,ValueError):gtk=False
    return {"python":sys.version.split()[0],"sqlite":sqlite3.sqlite_version,"gtk3_import":gtk,
            "commands":tools,"memory":memory,"backend":backend,"startup":startup,"service":daemon,
            "speech_recognition":{**stt.status(),"import_probe":probe(stt_python,"vosk","vosk"),"whisper_import_probe":probe(whisper_python,"faster_whisper","faster-whisper")},
            "speech_synthesis":{**voice.status(),"import_probe":probe(tts_python,"piper_tts","piper-tts")},
            "note":"Read-only readiness report; missing optional features do not invalidate the core. No model loading, repairs, downloads, microphone or playback."}
