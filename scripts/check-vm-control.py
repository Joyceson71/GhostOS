#!/usr/bin/env python3
"""Regression for the guest agent's delimited synchronization."""
import importlib.util
import json
from pathlib import Path
import socket
import tempfile
import threading

root=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("vm_control",root/"scripts/vm-test-control.py")
mod=importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

with tempfile.TemporaryDirectory() as temp:
    mod.base=Path(temp)
    server=socket.socket(socket.AF_UNIX)
    server.bind(str(mod.base/"agent.sock"))
    server.listen(1)
    failures=[]
    def mock():
        try:
            with server.accept()[0] as conn, conn.makefile("rwb") as stream:
                request=json.loads(stream.readline().lstrip(b"\xff"))
                assert request["execute"]=="guest-sync-delimited"
                token=request["arguments"]["id"]
                # Stale parser error and old response must not terminate sync.
                stream.write(b'{"error":{"class":"GenericError","desc":"stale parse error"}}\n')
                stream.write(b'{"return":0}\n')
                stream.write(b"\xff"+json.dumps({"return":token}).encode()+b"\n")
                stream.flush()
                request=json.loads(stream.readline())
                assert request["execute"]=="guest-ping"
                stream.write(b'{"return":{}}\n');stream.flush()
        except Exception as exc:
            failures.append(exc)
    thread=threading.Thread(target=mock,daemon=True)
    thread.start()
    agent=mod.Connection("agent.sock")
    assert agent.call("guest-ping")=={}
    agent.io.close();agent.sock.close()
    thread.join(timeout=5)
    server.close()
    assert not thread.is_alive()
    if failures:raise failures[0]
print("Guest agent synchronization regression passed.")
