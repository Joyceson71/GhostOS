#!/usr/bin/env python3
"""Isolated memory and streaming fixtures; never contact a real model."""
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.dont_write_bytecode=True
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"lib/ghostos"))
from luna_core.memory import Memory
from luna_core.provider import Ollama,Settings,BackendError
from luna_core.cli import parser

class Response(io.BytesIO):
    status=200

class Connection:
    def __init__(self,host,port,timeout):
        assert (host,port)==("127.0.0.1",11434)
        self.sock=None
    def request(self,method,path,body=None,headers=None):
        self.path=path
        if path=="/api/chat":
            data=json.loads(body)
            assert data["stream"] and not data["think"] and data["keep_alive"]==0
            assert "tools" not in data
    def getresponse(self):
        if self.path=="/api/tags":
            return Response(b'{"models":[{"name":"qwen3:1.7b","size":123},{"name":"remote:cloud","size":123}]}')
        return Response(b'{"message":{"content":"Hello"},"done":false}\n{"message":{"content":" Luna"},"done":true}\n')
    def close(self):pass

class Tests(unittest.TestCase):
    def test_memory(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"memory.sqlite3"
            db=Memory(path);ident=db.new_session("qwen3:1.7b")
            self.assertTrue(db.save_turn(ident,"hello","world"))
            self.assertFalse(db.save_turn(ident,"password=example","no"))
            db.set("model","qwen3:1.7b");db.audit("chat","completed")
            db=Memory(path)
            self.assertEqual(db.get("model"),"qwen3:1.7b")
            self.assertEqual(db.history(ident)[1]["content"],"world")
            self.assertEqual(db.sessions()[0]["messages"],2)
            self.assertEqual(path.stat().st_mode&0o777,0o600)
            with db.connect() as conn:
                self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],1)
                self.assertEqual(conn.execute("SELECT outcome FROM audit").fetchone()[0],"completed")
            db.delete(ident);self.assertEqual(db.sessions(),[])
            with db.connect() as conn:self.assertEqual(conn.execute("SELECT count(*) FROM messages").fetchone()[0],0)
            path.chmod(0o644)
            with self.assertRaises(ValueError):Memory(path)
    def test_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"link";p.symlink_to("/etc/passwd")
            with self.assertRaises(ValueError):Memory(p)
    def test_models_and_stream(self):
        client=Ollama(Connection)
        self.assertEqual(client.models(),[("qwen3:1.7b",123)])
        self.assertEqual("".join(client.stream(Settings(),"hello")),"Hello Luna")
        with self.assertRaises(BackendError):list(client.stream(Settings(model="remote:cloud"),"hello"))
    def test_backend_down(self):
        with self.assertRaises(BackendError):Ollama(lambda *a,**k:(_ for _ in ()).throw(ConnectionRefusedError())).models()
    def test_incomplete(self):
        class Broken(Connection):
            def getresponse(self):
                if self.path=="/api/chat":return Response(b'{"message":{"content":"partial"}}\n')
                return super().getresponse()
        with self.assertRaises(BackendError):list(Ollama(Broken).stream(Settings(),"hello"))
    def test_settings(self):
        with self.assertRaises(ValueError):Settings(context=99999)
        self.assertTrue(parser().parse_args(["chat","hi","--remember"]).remember)
    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            env=dict(os.environ,XDG_DATA_HOME=tmp)
            output=subprocess.check_output([str(root/"tools/luna"),"history"],env=env,text=True)
            self.assertEqual(json.loads(output),[])

if __name__=="__main__":unittest.main(verbosity=2)
