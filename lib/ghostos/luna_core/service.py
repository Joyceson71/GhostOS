"""Idle, private per-user control socket; Ollama starts only on request."""
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import stat
import subprocess
import time
import sqlite3

from .memory import Memory
from . import reminders,health_monitor
from .provider import Ollama,BackendError

UNIT="ghostos-luna.service"

def socket_path():
    runtime=os.environ.get("XDG_RUNTIME_DIR")
    if not runtime:raise ValueError("XDG_RUNTIME_DIR missing; use a graphical login session")
    base=Path(runtime)/"ghostos-luna"
    st=base.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
        raise ValueError("Luna runtime directory is not private")
    return base/"control.sock"

def backend_ready():
    try:return Ollama().models()
    except BackendError:return None

def request(command):
    if command not in ("status","start-backend"):raise ValueError("Unknown service request")
    try:
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as sock:
            sock.settimeout(25)
            sock.connect(str(socket_path()))
            sock.sendall((command+"\n").encode())
            with sock.makefile("rb") as stream:raw=stream.readline(16385)
        if len(raw)>16384:raise ValueError("Service response exceeds limit")
        data=json.loads(raw)
        if not isinstance(data,dict):raise ValueError("Invalid service reply")
        return data
    except (OSError,ValueError) as exc:
        raise ValueError("Luna service unavailable; run luna startup enable") from exc

def ensure_backend(backend):
    """Start the existing local backend only on an explicit chat/UI request."""
    try:return backend.models()
    except BackendError:
        try:result=request("start-backend")
        except ValueError as exc:
            raise BackendError("Local backend unavailable; enable Luna startup or run ollama serve") from exc
        if result.get("error") or result.get("backend")!="ready":
            raise BackendError("Local Ollama could not start; inspect the Luna user service journal")
        return backend.models()

def startup(operation):
    args={"status":["is-enabled",UNIT],"enable":["enable","--now",UNIT],"disable":["disable","--now",UNIT]}
    if operation not in args:raise ValueError("Invalid startup operation")
    proc=subprocess.run(["systemctl","--user",*args[operation]],capture_output=True,text=True,timeout=20)
    if operation=="status":
        return {"enabled":proc.stdout.strip()=="enabled","state":proc.stdout.strip() or "unavailable"}
    if proc.returncode:raise ValueError("systemd user service operation failed: "+proc.stderr.strip()[:300])
    return {"enabled":operation=="enable"}

class Controller:
    def __init__(self):
        self.memory=Memory();self.child=None;self.health=health_monitor.Monitor(self.memory)
    def status(self):
        return {"service":"ready","memory":"ready","backend_managed":bool(self.child and self.child.poll() is None)}
    def dispatch(self,command):
        if command=="status":return self.status()
        if command!="start-backend":return {"error":"Unsupported request"}
        models=backend_ready()
        if models is not None:return {**self.status(),"backend":"ready","models":len(models)}
        if not shutil.which("ollama"):return {"error":"Ollama missing; install it explicitly"}
        if self.child and self.child.poll() is None:
            return {"error":"Managed Ollama is still starting; refresh shortly"}
        env=dict(os.environ,OLLAMA_HOST="127.0.0.1:11434",OLLAMA_NO_CLOUD="1")
        self.child=subprocess.Popen(["ollama","serve"],env=env,stdin=subprocess.DEVNULL)
        deadline=time.monotonic()+12
        while time.monotonic()<deadline:
            if self.child.poll() is not None:return {"error":"Ollama exited; inspect journalctl --user -u "+UNIT}
            models=backend_ready()
            if models is not None:return {**self.status(),"backend":"ready","models":len(models)}
            time.sleep(.25)
        return {"error":"Ollama not ready yet; refresh or inspect service journal"}
    def close(self):
        if self.child and self.child.poll() is None:
            self.child.terminate()
            try:self.child.wait(timeout=4)
            except subprocess.TimeoutExpired:self.child.kill();self.child.wait()

def serve():
    path=socket_path()
    if path.exists():
        # RuntimeDirectory belongs to the service. Refuse non-socket entries.
        st=path.lstat()
        if not stat.S_ISSOCK(st.st_mode) or st.st_uid!=os.getuid():raise ValueError("Unsafe existing control socket")
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as probe:
            probe.settimeout(1)
            try:probe.connect(str(path))
            except ConnectionRefusedError:path.unlink()
            else:raise ValueError("Luna service already running")
    controller=Controller()
    bound=False
    def stop(*_):raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,stop)
    try:
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as listener:
            listener.bind(str(path));bound=True;path.chmod(0o600);listener.listen(4)
            reminders.recover_interrupted(controller.memory)
            listener.settimeout(reminders.POLL_SECONDS)
            next_poll=0.
            while True:
                now=time.monotonic()
                if now>=next_poll:
                    try:reminders.poll(controller.memory)
                    except (OSError,ValueError,sqlite3.Error,subprocess.SubprocessError):
                        pass  # Retain pending/unconfirmed state; never kill the control socket.
                    try:controller.health.poll()
                    except (OSError,ValueError,sqlite3.Error,subprocess.SubprocessError):
                        pass
                    next_poll=time.monotonic()+reminders.POLL_SECONDS
                listener.settimeout(max(.1,next_poll-time.monotonic()))
                try:client,_=listener.accept()
                except socket.timeout:continue
                with client:
                    client.settimeout(2)
                    try:
                        with client.makefile("rb") as stream:raw=stream.readline(65)
                        command=raw.decode("ascii").strip() if len(raw)<=64 else ""
                        result=controller.dispatch(command)
                        client.sendall((json.dumps(result)+"\n").encode())
                    except (OSError,ValueError,UnicodeError):pass
    except KeyboardInterrupt:return 0
    finally:
        controller.close()
        if bound:path.unlink(missing_ok=True)
