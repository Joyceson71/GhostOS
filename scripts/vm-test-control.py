#!/usr/bin/env python3
"""Local, explicit clipboard and input checks for the trusted GhostOS test VM."""
import argparse
import base64
import json
import os
from pathlib import Path
import socket
import subprocess
import time

base = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")) / "ghostos-testbench"
class Connection:
    def __init__(self, name, qmp=False):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(8)
        self.sock.connect(str(base / name))
        self.io = self.sock.makefile("rwb")
        if qmp:
            self.read()
            self.call("qmp_capabilities")
        else:
            # Synchronize with the guest agent and discard stale responses.
            token = time.time_ns() % (2**53)
            if self.call("guest-sync", {"id": token}) != token:
                raise RuntimeError("Guest agent synchronization failed")
    def read(self):
        line = self.io.readline()
        if not line:
            raise RuntimeError("VM control connection closed")
        return json.loads(line.lstrip(b"\xff"))
    def call(self, cmd, args=None):
        req = {"execute": cmd}
        if args is not None:
            req["arguments"] = args
        self.io.write(json.dumps(req).encode() + b"\n")
        self.io.flush()
        while True:
            reply = self.read()
            if "error" in reply:
                raise RuntimeError(str(reply["error"]))
            if "return" in reply:
                return reply["return"]

def execute(agent, path, args=(), data=None):
    req = {"path": path, "arg": list(args), "capture-output": True}
    if data is not None:
        req["input-data"] = base64.b64encode(data).decode()
    pid = agent.call("guest-exec", req)["pid"]
    for _ in range(100):
        result = agent.call("guest-exec-status", {"pid": pid})
        if result.get("exited"):
            if result.get("exitcode") != 0:
                raise RuntimeError(f"Guest command failed ({result.get('exitcode')})")
            return base64.b64decode(result.get("out-data", ""))
        time.sleep(0.1)
    raise RuntimeError("Guest command did not complete")

def clipboard(agent, action):
    # Only the disposable live user is supported by this test helper.
    uid = execute(agent, "/usr/bin/id", ["-u", "ghost"]).decode().strip()
    if not uid.isdecimal():
        raise RuntimeError("Cannot identify live guest user")
    runtime = f"/run/user/{uid}"
    found = execute(agent, "/usr/bin/find", [runtime, "-maxdepth", "1", "-type", "s", "-name", "wayland-*"]).decode().splitlines()
    if len(found) != 1:
        raise RuntimeError("Expected exactly one active live Wayland socket")
    env = ["-u", "ghost", "--", "/usr/bin/env", f"XDG_RUNTIME_DIR={runtime}", f"WAYLAND_DISPLAY={Path(found[0]).name}"]
    if action == "push":
        data = subprocess.check_output(["wl-paste", "--no-newline", "--type", "text"])
        if len(data)>1024*1024:
            raise RuntimeError("Text clipboard exceeds 1 MiB")
        execute(agent, "/usr/bin/runuser", env+["/usr/bin/bash", "-c", "exec /usr/bin/wl-copy --type text/plain >/dev/null 2>&1"], data)
    else:
        data = execute(agent, "/usr/bin/runuser", env+["/usr/bin/wl-paste", "--no-newline", "--type", "text"])
        subprocess.run(["wl-copy", "--type", "text/plain"], input=data, check=True)
    print("Text clipboard transferred.")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["status","terminal","push","pull"])
    action=parser.parse_args().action
    if action == "terminal":
        qmp=Connection("qmp.sock", qmp=True)
        qmp.call("human-monitor-command", {"command-line":"sendkey ctrl-alt-t"})
        print("Sent guest terminal shortcut through QEMU, bypassing host shortcuts.")
        return
    agent=Connection("agent.sock")
    if action == "status":
        agent.call("guest-ping")
        print("Guest agent: reachable")
        print("Guest OS:",execute(agent,"/usr/bin/uname",["-r"]).decode().strip())
    else:
        clipboard(agent,action)
if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as e:
        raise SystemExit(f"Testbench: {e}")
