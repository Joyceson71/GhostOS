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
from luna_core.provider import Ollama,Settings,BackendError,Cancellation,Cancelled
from luna_core.cli import parser
from luna_core import projects,actions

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
    def test_memory_backup_and_staged_recovery(self):
        from luna_core import recovery
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);db=Memory(base/"memory.sqlite3")
            ident=db.new_session("qwen3:1.7b")
            db.save_turn(ident,"before snapshot","original")
            saved=recovery.backup(base)
            self.assertEqual(saved["status"],"verified")
            self.assertEqual(Path(saved["path"]).stat().st_mode&0o777,0o600)
            self.assertEqual(recovery.listing(base)[0]["id"],saved["id"])
            db.save_turn(ident,"after snapshot","new")
            staged=recovery.recover(saved["id"],base)
            self.assertEqual(len(Memory(staged["database"]).history(ident)),2)
            self.assertEqual(len(db.history(ident)),4)
            with self.assertRaises(ValueError):recovery.recover("../memory.sqlite3",base)
            other=base/"fake.sqlite3";other.write_bytes(b"not a database");other.chmod(0o600)
            with self.assertRaises(sqlite3.Error):recovery.verify(other)
            link=base/"link.sqlite3";link.symlink_to(db.path)
            with self.assertRaises(ValueError):recovery.verify(link)
            self.assertEqual(parser().parse_args(["memory-recover",saved["id"]]).snapshot,saved["id"])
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
                self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],5)
                self.assertEqual(conn.execute("SELECT outcome FROM audit").fetchone()[0],"completed")
            db.delete(ident);self.assertEqual(db.sessions(),[])
            with db.connect() as conn:self.assertEqual(conn.execute("SELECT count(*) FROM messages").fetchone()[0],0)
            path.chmod(0o644)
            with self.assertRaises(ValueError):Memory(path)
    def test_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"link";p.symlink_to("/etc/passwd")
            with self.assertRaises(ValueError):Memory(p)
    def test_memory_rechecks_permissions_and_sidecars(self):
        from luna_core import recovery
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"memory.sqlite3"
            memory=Memory(path)
            with memory.connect() as db:
                self.assertEqual(db.execute("PRAGMA trusted_schema").fetchone()[0],0)
            path.chmod(0o644)
            with self.assertRaises(ValueError):memory.get("model")
            path.chmod(0o600)
            for suffix in ("-journal","-wal","-shm"):
                side=Path(str(path)+suffix)
                side.symlink_to("/dev/null")
                with self.assertRaises(ValueError):memory.get("model")
                with self.assertRaises(ValueError):recovery.verify(path)
                side.unlink()
                side.touch(mode=0o644)
                side.chmod(0o644)
                with self.assertRaises(ValueError):memory.get("model")
                side.unlink()
            alias=Path(tmp)/"hardlink"
            os.link(path,alias)
            with self.assertRaises(ValueError):memory.get("model")
            alias.unlink()
            self.assertIsNone(memory.get("model"))

    def test_control_socket_strict_protocol(self):
        import socket,struct
        from unittest.mock import Mock
        from luna_core import service
        for raw,expected in ((b"status\n","status"),(b"start-backend\n","start-backend"),
                (b" status\n",""),(b"status\r\n",""),(b"status\nextra",""),
                (b"status",""),(b"x"*65,"")):
            left,right=socket.socketpair()
            with left,right:
                self.assertTrue(service.same_user(left))
                right.sendall(raw);right.shutdown(socket.SHUT_WR)
                self.assertEqual(service.read_command(left),expected)
        fake=Mock()
        fake.getsockopt.return_value=struct.pack("3i",1,os.getuid()+1,0)
        self.assertFalse(service.same_user(fake))
        fake.getsockopt.side_effect=OSError
        self.assertFalse(service.same_user(fake))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"control.sock"
            path.symlink_to("/dev/null")
            with self.assertRaises(ValueError):service.checked_socket(path)
    def test_offline_developer_audit(self):
        from luna_core import dev_audit
        with tempfile.TemporaryDirectory() as tmp:
            repo=Path(tmp)
            def git(*args):subprocess.run(["git","-C",tmp,*args],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            git("init")
            (repo/"README.md").write_text("Clean fixture")
            git("add","README.md")
            self.assertEqual(dev_audit.audit(repo)["status"],"no_selected_findings")
            marker="ghp_"+"a"*36
            (repo/"tracked.txt").write_text(marker)
            (repo/".env").write_text("fixture")
            (repo/"untracked.txt").write_text(marker)
            (repo/"package-lock.json").write_text(json.dumps({"lockfileVersion":3,"packages":{"":{},"node_modules/x":{"resolved":"http://example.invalid/x","hasInstallScript":True}}}))
            git("add","tracked.txt",".env","package-lock.json")
            git("config","core.hooksPath","/unused-fixture")
            (repo/"tracked.txt").write_text("unstaged change")
            result=dev_audit.audit(repo)
            self.assertEqual(result["secret_marker_paths"],["tracked.txt"])
            self.assertEqual(result["risky_paths"],[".env"])
            self.assertEqual(result["npm_locks"][0]["nonstandard_source"],1)
            self.assertEqual(result["npm_locks"][0]["install_script"],1)
            self.assertEqual(result["npm_locks"][0]["missing_integrity"],1)
            entry={"resolved":"https://registry.npmjs.org/x/-/x-1.0.0.tgz","integrity":"sha512-YQ=="}
            check=dev_audit.lock_review(json.dumps({"lockfileVersion":3,"packages":{"node_modules/x":entry}}))
            self.assertEqual(check["missing_integrity"],1)

            self.assertEqual(result["local_executable_git_config_count"],1)
            self.assertNotIn(marker,json.dumps(result))
            self.assertNotIn("example.invalid",json.dumps(result))
            self.assertNotIn("untracked.txt",json.dumps(result))
            self.assertEqual(result["vulnerability_scan"],"not_performed")
            self.assertEqual(parser().parse_args(["dev-audit",tmp]).path,tmp)

    def test_adversarial_model_response_boundaries(self):
        # Model output is data, not permission to call a tool.
        class Hostile(Connection):
            body=b""
            def getresponse(self):
                return super().getresponse() if self.path=="/api/tags" else Response(self.body)
        for raw in (
            b'{"message":{"tool_calls":[{"function":{"name":"exec","arguments":{}}}]},"done":true}'+bytes([10]),
            b'{"message":{"content":123},"done":true}'+bytes([10]),
            b'{"message":[],"done":true}'+bytes([10]),
            b'{"error":"fixture"}'+bytes([10]),
            b'{"message":{"content":"'+b"x"*65536+b'"},"done":true}'+bytes([10]),
        ):
            Hostile.body=raw
            with self.assertRaises(BackendError):
                list(Ollama(Hostile).stream(Settings(),"Review fixture"))
    def test_control_socket_total_deadline(self):
        from luna_core import service
        from unittest.mock import Mock
        client=Mock()
        client.recv.return_value=b"s"
        with patch.object(service.time,"monotonic",side_effect=[0.,.1,1.9,2.01]):
            self.assertEqual(service.read_command(client),"")
        self.assertEqual(client.recv.call_count,2)
        timeouts=[args[0] for args,kwargs in client.settimeout.call_args_list]
        self.assertGreater(timeouts[0],timeouts[1])
    def test_models_and_stream(self):
        client=Ollama(Connection)
        self.assertEqual(client.models(),[("qwen3:1.7b",123)])
        self.assertEqual("".join(client.stream(Settings(),"hello")),"Hello Luna")
        with self.assertRaises(BackendError):list(client.stream(Settings(model="remote:cloud"),"hello"))
    def test_latency_and_retention(self):
        class Warm(Connection):
            def request(self,method,path,body=None,headers=None):
                self.path=path
                if path=="/api/chat":
                    data=json.loads(body)
                    self_test.assertEqual(data["keep_alive"],30)
                    self_test.assertFalse(data["think"])
                    self_test.assertNotIn("tools",data)
                    self_test.assertEqual(data["messages"][-2]["content"],"recent")
            def getresponse(self):
                if self.path=="/api/chat":
                    return Response(b'{"message":{"content":"hi"},"done":true,"eval_count":10,"eval_duration":2000000000,"load_duration":1000000}\n')
                return super().getresponse()
        self_test=self
        metrics={}
        self.assertEqual("".join(Ollama(Warm).stream(Settings(keep_alive=30),"hello",[{"role":"assistant","content":"recent"}],metrics=metrics)),"hi")
        self.assertEqual(metrics["tokens_per_second"],5)
        self.assertEqual(metrics["load_seconds"],.001)
        self.assertIsNotNone(metrics["first_text_seconds"])
        for value in (-1,61,True):
            with self.assertRaises(ValueError):Settings(keep_alive=value)
    def test_on_demand_backend(self):
        from luna_core import service
        from unittest.mock import Mock
        backend=Mock()
        backend.models.side_effect=[BackendError("offline"),[("qwen3:1.7b",123)]]
        with patch.object(service,"request",return_value={"backend":"ready"}) as request:
            self.assertEqual(service.ensure_backend(backend),[("qwen3:1.7b",123)])
            request.assert_called_once_with("start-backend")
        backend.models.side_effect=None;backend.models.return_value=[]
        with patch.object(service,"request") as request:
            self.assertEqual(service.ensure_backend(backend),[])
            request.assert_not_called()
    def test_semantic_recall_scope_fallback_and_delete(self):
        from luna_core import recall,semantic,provider
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            db=Memory(Path(tmp)/"memory.sqlite3")
            with db.connect() as conn:
                conn.execute("INSERT INTO projects(id,name,path,snapshot) VALUES(1,'one','/one','{}'),(2,'two','/two','{}')")
            one=db.new_session("qwen3:1.7b",1);two=db.new_session("qwen3:1.7b",2)
            personal=db.new_session("qwen3:1.7b")
            db.save_turn(one,"The program takes twenty seconds before answering.","Noted")
            db.save_turn(two,"Private other project.","Noted")
            db.save_turn(personal,"Unscoped content.","Noted")
            query="Slow reply latency"
            def encoder(texts):
                self.assertEqual(len(texts),2)
                self.assertEqual(texts[0],query)
                self.assertEqual(texts[1],"The program takes twenty seconds before answering.")
                return [[1.,0.],[.9,.43589]]
            hits=semantic.search(db,query,1,encoder=encoder)
            self.assertEqual(hits[0]["session"],one)
            self.assertEqual(hits[0]["method"],"semantic")
            self.assertEqual(recall.search(db,query,1,mode="lexical"),[])
            with patch.object(semantic,"search",return_value=hits):
                db.set("recall_mode","hybrid")
                self.assertEqual(recall.search(db,query,1)[0]["session"],one)
            with patch.object(semantic,"search",side_effect=provider.BackendError("offline")):
                self.assertEqual(recall.search(db,"program",1)[0]["session"],one)
            self.assertEqual(semantic.search(db,query,1,one,encoder=encoder),[])
            db.delete(one)
            self.assertEqual(semantic.search(db,query,1,encoder=encoder),[])
            self.assertTrue(all(len(x)<=300 for x in semantic.chunks("a"*2000)))
            self.assertEqual(parser().parse_args(["recall-mode","hybrid"]).mode,"hybrid")
            self.assertEqual(provider.eligible({"models":[{"name":"all-minilm:22m","size":46000000}]}),[])
    def test_semantic_embedding_response_validation(self):
        from luna_core import semantic,provider
        from unittest.mock import Mock
        v=[1.]+[0.]*383
        for vectors in ([v],[v[:-1]],[[0.]*384],[[float("nan")]+v[1:]]):
            conn=Mock();response=Mock()
            response.read.return_value=json.dumps({"embeddings":vectors}).encode()
            backend=Mock();backend._request.return_value=(conn,response)
            if vectors==[v]:
                self.assertEqual(semantic.embed(["fixture"],backend),[v])
                self.assertEqual(backend._request.call_args.args[1],"/api/embed")
                self.assertEqual(backend._request.call_args.args[2]["model"],semantic.MODEL)
            else:
                with self.assertRaises(provider.BackendError):semantic.embed(["fixture"],backend)
            conn.close.assert_called_once()
    def test_consolidated_memory_scope_and_provenance(self):
        from luna_core import consolidation,recall
        with tempfile.TemporaryDirectory() as tmp:
            db,repo=self.action_fixture(tmp)
            pid=projects.project(db,"Fixture")["id"]
            first=consolidation.add(db,"decision","editor","VS Code",pid)
            second=consolidation.add(db,"decision","Editor","VS Code",pid)
            third=consolidation.add(db,"decision","editor","Neovim",pid)
            consolidation.add(db,"decision","editor","Other scope")
            sid=db.new_session("qwen3:1.7b",pid)
            db.save_turn(sid,"Fact: database = SQLite","Fact: editor = hallucinated")
            report=consolidation.report(db,pid)
            self.assertEqual(report["explicit_notes"],4)
            self.assertEqual(report["duplicates"],1)
            self.assertEqual(report["conflicts"],1)
            rows=recall.search(db,"what is the editor",pid,mode="lexical")
            self.assertEqual(rows[0]["method"],"consolidated")
            self.assertEqual(len(rows),1)
            self.assertIn("CONFLICT",rows[0]["excerpt"])
            self.assertIn("VS Code",rows[0]["excerpt"])
            self.assertIn("Neovim",rows[0]["excerpt"])
            self.assertNotIn("Other scope",rows[0]["excerpt"])
            db.delete(third["session"])
            self.assertEqual(consolidation.report(db,pid)["conflicts"],0)
            self.assertNotIn("Neovim",recall.search(db,"editor",pid,mode="lexical")[0]["excerpt"])
            self.assertEqual(consolidation.report(db,pid,second["session"])["duplicates"],0)
            with self.assertRaises(ValueError):consolidation.add(db,"fact","password","fixture")
            self.assertIsNone(consolidation.parse("Please run ls"))
            with self.assertRaises(ValueError):consolidation.add(db,"fact","bad = key","value")
            consolidation.add(db,"fact","OS","Linux",pid)
            self.assertEqual(recall.search(db,"OS",pid,mode="lexical")[0]["method"],"consolidated")
            self.assertEqual(parser().parse_args(["memory-note","fact","editor","vim"]).kind,"fact")
    def test_scoped_recall(self):
        from luna_core import recall
        with tempfile.TemporaryDirectory() as tmp:
            db=Memory(Path(tmp)/"memory.sqlite3")
            with db.connect() as conn:
                conn.execute("INSERT INTO projects(id,name,path,snapshot) VALUES(1,'one','/one','{}'),(2,'two','/two','{}')")
            one=db.new_session("qwen3:1.7b",1)
            two=db.new_session("qwen3:1.7b",2)
            personal=db.new_session("qwen3:1.7b")
            db.save_turn(one,"Use PostgreSQL for quiz leaderboard","Assistant suggestion")
            db.save_turn(two,"Use PostgreSQL for private other project","Other")
            db.save_turn(personal,"Use PostgreSQL for personal notes","Personal")
            rows=recall.search(db,"PostgreSQL leaderboard",1)
            self.assertEqual([r["session"] for r in rows],[one])
            self.assertNotIn("other project",recall.context(rows))
            self.assertEqual(recall.search(db,"PostgreSQL",1,one),[])
            self.assertEqual(recall.search(db,"PostgreSQL")[0]["session"],personal)
            self.assertEqual(recall.search(db,"the and"),[])
            db.delete(one)
            self.assertEqual(recall.search(db,"PostgreSQL",1),[])
    def test_code_proposal_and_stale_guard(self):
        from luna_core import coding
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);repo=base/"repo";repo.mkdir()
            subprocess.run(["git","-C",str(repo),"init","-b","main"],check=True,capture_output=True)
            subprocess.run(["git","-C",str(repo),"-c","user.name=Fixture","-c","user.email=fixture@example.invalid","commit","--allow-empty","-m","init"],check=True,capture_output=True)
            private=base/"private";private.mkdir(mode=0o700)
            db=Memory(private/"memory.sqlite3")
            projects.register(db,"Fixture",repo)
            file=repo/"sample.py";file.write_text("x = 1\n")
            text,sha=coding.source(db,"Fixture","sample.py")
            self.assertEqual(text,"x = 1\n")
            self.assertIn("untrusted",coding.prompt_for("sample.py",text,"change x",True))
            new=coding.replacement(json.dumps({"replacement":"x = 2\n"}))
            self.assertIn("+x = 2",actions.edit(db,"Fixture","sample.py",new,expected_sha256=sha)["preview"])
            self.assertEqual(file.read_text(),text)
            with self.assertRaises(BackendError):coding.replacement('{"replacement":"x","command":"other"}')
            with self.assertRaises(BackendError):coding.replacement("invalid")
            file.write_text("x = 3\n")
            with self.assertRaises(ValueError):
                actions.edit(db,"Fixture","sample.py",new,lambda *_:True,expected_sha256=sha)
            self.assertEqual(file.read_text(),"x = 3\n")
    def test_coding_agent_review_apply_and_rollback(self):
        from luna_core import agent
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as tmp:
            db,repo=self.action_fixture(tmp)
            path=repo/"main.py";original=path.read_bytes()
            (repo/"untracked.py").write_text("print('original')")
            report=agent.discover(db,"Fixture","original")
            self.assertEqual(report["candidates"][0]["path"],"main.py")
            prepared=agent.prepare(db,"Fixture","Change original to revised")
            self.assertEqual(prepared["files"],["main.py"])
            self.assertTrue(prepared["automatic_selection"])
            class Backend:
                def stream(self,settings,prompt,metrics,**options):
                    assert options["json_output"]
                    metrics["done_reason"]="stop"
                    yield json.dumps({"replacement":"print('revised')"+chr(10)})
            proposal=agent.propose(db,prepared,Backend(),"qwen3:1.7b")
            self.assertEqual(proposal["static_check"]["status"],"passed")
            self.assertEqual(path.read_bytes(),original)
            self.assertEqual(agent.apply(db,"Fixture",proposal,lambda *_:False)["status"],"declined")
            self.assertEqual(path.read_bytes(),original)
            result=agent.apply(db,"Fixture",proposal,lambda *_:True)
            self.assertEqual(result["status"],"patch_verified")
            ident=result["edit"]["id"]
            self.assertEqual(path.read_text(),"print('revised')"+chr(10))
            self.assertIn("original",agent.rollback(db,"Fixture",ident)["preview"])
            path.write_text("print('newer')")
            with self.assertRaises(ValueError):agent.rollback(db,"Fixture",ident,lambda *_:True)
            path.write_bytes(proposal["replacement"])
            self.assertTrue(agent.rollback(db,"Fixture",ident,lambda *_:True)["applied"])
            self.assertEqual(path.read_bytes(),original)
            with self.assertRaises(ValueError):agent.prepare(db,"Fixture","Change",["untracked.py"])
            with self.assertRaises(ValueError):agent.apply(db,"Fixture",{"multi_file":True},lambda *_:True)
            with self.assertRaises(ValueError):agent.apply(db,"Fixture",proposal,lambda *_:True,"untracked.py")
            self.assertEqual(path.read_bytes(),original)
            class Incomplete(Backend):
                def stream(self,settings,prompt,metrics,**options):
                    metrics["done_reason"]="length";yield "{}"
            with self.assertRaises(BackendError):agent.propose(db,prepared,Incomplete(),"qwen3:1.7b")
            self.assertEqual(parser().parse_args(["code-agent","Fixture","change","--discover"]).discover,True)
    def test_personalized_learning_scope_revisions_and_opt_in(self):
        from luna_core import learning,recall,semantic,conversation
        with tempfile.TemporaryDirectory() as tmp:
            db,repo=self.action_fixture(tmp)
            pid=projects.project(db,"Fixture")["id"]
            a=learning.teach(db,"correction","database","Use SQLite",pid)
            b=learning.teach(db,"correction","Database","Use PostgreSQL",pid)
            self.assertEqual(a["id"],b["id"])
            self.assertEqual(b["revisions"],2)
            self.assertFalse(learning.teach(db,"correction","database","Use PostgreSQL",pid)["changed"])
            learning.teach(db,"style","response","concise",pid)
            learning.teach(db,"correction","database","Other scope")
            self.assertEqual(learning.context(db,"Which database?",pid),"")
            self.assertEqual(learning.context(db,"Which database?",pid,False),"")
            text=learning.context(db,"Which database.",pid,True)
            self.assertIn("Use PostgreSQL",text)
            self.assertIn("Response style: concise",text)
            self.assertNotIn("Use SQLite",text)
            self.assertNotIn("Other scope",text)
            self.assertNotIn("PostgreSQL",learning.context(db,"unrelated",pid,True))
            self.assertNotIn("PostgreSQL",learning.context(db,"databases",pid,True))
            self.assertEqual(learning.context(db,"database password=fixture",pid,True),"")
            self.assertEqual(recall.search(db,"database",pid,mode="lexical"),[])
            self.assertEqual(semantic.search(db,"database",pid,encoder=lambda _:self.fail("Learning notes must not enter embeddings")),[])
            with self.assertRaises(ValueError):learning.teach(db,"correction","api key","fixture",pid)
            with self.assertRaises(ValueError):learning.teach(db,"style","response","arbitrary",pid)
            db.set("learning_mode","on")
            self.assertIn("PostgreSQL",learning.context(db,"database",pid))
            self.assertEqual(learning.context(db,"database",pid,False),"")
            class Backend:
                def stream(self,settings,prompt,history,metrics,**options):
                    self.options=options;metrics["done_reason"]="stop";yield "ready"
            backend=Backend()
            conv=conversation.Conversation(db,backend,"qwen3:1.7b",project=pid)
            conv.reply("database")
            self.assertIn("PostgreSQL",backend.options["learning_context"])
            self.assertEqual(len(db.history(a["id"],100)),2)
            with self.assertRaises(ValueError):learning.remove(db,a["id"])
            learning.remove(db,a["id"],pid)
            self.assertNotIn("PostgreSQL",learning.context(db,"database",pid))
            self.assertNotIn("SQLite",learning.context(db,"database",pid))
            self.assertIn("Other scope",learning.context(db,"database"))
            self.assertIsNone(parser().parse_args(["chat","hello"]).learned)
            self.assertTrue(parser().parse_args(["chat","hello","--learned"]).learned)
            self.assertFalse(parser().parse_args(["chat","hello","--no-learned"]).learned)
    def test_learning_context_payload_and_structured_exclusion(self):
        test=self
        class Capture(Connection):
            def request(self,method,path,body=None,headers=None):
                super().request(method,path,body,headers)
                if path=="/api/chat":
                    data=json.loads(body)
                    text=json.dumps(data["messages"])
                    test.assertEqual(data["messages"][-1]["content"],"database")
                    test.assertNotIn("tools",data)
                    if "format" in data:test.assertNotIn("Use SQLite",text)
                    else:
                        test.assertIn("user-approved",text)
                        test.assertIn("Use SQLite",text)
                        test.assertIn("Current request takes precedence",text)
        context="User correction about database: Use SQLite"
        self.assertEqual("".join(Ollama(Capture).stream(Settings(),"database",learning_context=context)),"Hello Luna")
        self.assertEqual("".join(Ollama(Capture).stream(Settings(),"database",learning_context=context,json_output=True)),"Hello Luna")
    def test_unified_orchestration_and_fail_stop(self):
        from luna_core import orchestrator,consolidation,actions
        with tempfile.TemporaryDirectory() as tmp:
            db,repo=self.action_fixture(tmp)
            pid=projects.project(db,"Fixture")["id"]
            consolidation.add(db,"decision","original","keep context",pid)
            export=Path(tmp)/"page.txt";export.write_text("Local documentation")
            source=repo/"main.py";before=source.read_bytes()
            class Backend:
                def stream(self,settings,prompt,metrics,**options):
                    assert "Local documentation" not in prompt
                    metrics["done_reason"]="stop"
                    yield json.dumps({"replacement":"print(42)"+chr(10)})
            plan=orchestrator.compile_plan(db,"Fixture","Change original",["main.py"],str(export))
            self.assertEqual(plan["stages"],["project","memory","source","system","page","proposal"])
            self.assertEqual(source.read_bytes(),before)
            self.assertFalse(any(r["kind"]=="orchestration" for r in actions.activity(db,"Fixture")))
            result=orchestrator.execute(db,plan,Backend(),"qwen3:1.7b")
            self.assertEqual(result["status"],"completed")
            self.assertEqual(len(result["steps"]),6)
            self.assertEqual(result["steps"][1]["result"]["matches"][0]["method"],"consolidated")
            self.assertEqual(source.read_bytes(),before)
            journal=next(r for r in actions.activity(db,"Fixture") if r["id"]==result["id"])
            self.assertNotIn("Local documentation",json.dumps(journal))
            self.assertNotIn("Change original",json.dumps(journal))
            export.write_text("changed")
            with self.assertRaises(ValueError):orchestrator.execute(db,plan,Backend(),"qwen3:1.7b")
            plan=orchestrator.compile_plan(db,"Fixture","Change original",["main.py"],apply=True)
            result=orchestrator.execute(db,plan,Backend(),"qwen3:1.7b",lambda *_:False)
            self.assertEqual(result["status"],"stopped")
            self.assertEqual(source.read_bytes(),before)
            result=orchestrator.execute(db,plan,Backend(),"qwen3:1.7b",lambda *_:True)
            self.assertEqual(result["status"],"completed")
            self.assertEqual(source.read_text(),"print(42)"+chr(10))
            self.assertIn("child_id",result["steps"][-1])
            with self.assertRaises(ValueError):orchestrator.execute(db,plan,Backend(),"qwen3:1.7b",lambda *_:True)
            plan=orchestrator.compile_plan(db,"Fixture","original")
            with patch.object(orchestrator.repo_search,"search",side_effect=ValueError("fixture failure")):
                result=orchestrator.execute(db,plan)
            self.assertEqual(result["status"],"failed")
            self.assertEqual(result["not_run"],1)
            self.assertEqual(result["steps"][-1]["operation"],"source")
            self.assertTrue(parser().parse_args(["orchestrate","Fixture","original","--run"]).run)
    def test_multi_agent_apply_recover_and_guards(self):
        from luna_core import agent,multi_agent,actions
        with tempfile.TemporaryDirectory() as tmp:
            db,repo=self.action_fixture(tmp)
            (repo/"settings.json").write_text('{"value":1}'+chr(10))
            (repo/"check.py").write_text("assert True"+chr(10))
            subprocess.run(["git","-C",str(repo),"add","settings.json","check.py"],check=True)
            names=["main.py","settings.json"]
            originals={p:(repo/p).read_bytes() for p in names}
            replacements={"main.py":b"print(2)"+bytes([10]),"settings.json":b'{"value":2}'+bytes([10])}
            class Backend:
                def stream(self,settings,prompt,metrics,**options):
                    assert "json_schema" in options
                    metrics["done_reason"]="stop"
                    yield json.dumps({"changes":[{"path":p,"replacement":v.decode()} for p,v in replacements.items()]})
            prepared=agent.prepare(db,"Fixture","Change both values to two",names)
            proposal=agent.propose(db,prepared,Backend(),"qwen3:1.7b")
            self.assertTrue(proposal["multi_file"])
            self.assertEqual({p:(repo/p).read_bytes() for p in names},originals)
            seen=[]
            def decline(ident,preview):
                seen.append(preview);return False
            self.assertEqual(agent.apply(db,"Fixture",proposal,decline)["status"],"declined")
            self.assertEqual(len(seen),1)
            self.assertTrue(all(p in seen[0] for p in names))
            self.assertEqual({p:(repo/p).read_bytes() for p in names},originals)
            seen.clear()
            def approve(ident,preview):
                seen.append(preview);return True
            result=agent.apply(db,"Fixture",proposal,approve)
            self.assertEqual(result["status"],"patch_verified")
            self.assertEqual(len(seen),1)
            self.assertEqual({p:(repo/p).read_bytes() for p in names},replacements)
            ident=result["id"]
            self.assertIn("main.py",multi_agent.rollback(db,"Fixture",ident)["preview"])
            (repo/"settings.json").write_text('{"value":3}')
            with self.assertRaises(ValueError):multi_agent.rollback(db,"Fixture",ident,approve)
            self.assertEqual((repo/"main.py").read_bytes(),replacements["main.py"])
            (repo/"settings.json").write_bytes(replacements["settings.json"])
            self.assertTrue(multi_agent.rollback(db,"Fixture",ident,approve)["applied"])
            self.assertEqual({p:(repo/p).read_bytes() for p in names},originals)
            self.assertEqual(multi_agent.rollback(db,"Fixture",ident)["status"],"already_restored")
            # Simulate a failed write on the second file, after the first is applied.
            actual_edit=actions.edit
            def interrupted(memory,project,path,new,confirm=None,expected_sha256=None):
                if confirm and path=="settings.json":raise OSError("fixture write failure")
                return actual_edit(memory,project,path,new,confirm,expected_sha256)
            with patch.object(actions,"edit",side_effect=interrupted):
                partial=agent.apply(db,"Fixture",proposal,approve)
            self.assertEqual(partial["status"],"partial_or_unconfirmed")
            self.assertEqual((repo/"main.py").read_bytes(),replacements["main.py"])
            self.assertEqual((repo/"settings.json").read_bytes(),originals["settings.json"])
            self.assertTrue(multi_agent.rollback(db,"Fixture",partial["id"],approve)["applied"])
            self.assertEqual({p:(repo/p).read_bytes() for p in names},originals)
            def stale(ident,preview):
                (repo/"settings.json").write_text('{"value":99}');return True
            self.assertEqual(agent.apply(db,"Fixture",proposal,stale)["status"],"partial_or_unconfirmed")
            self.assertEqual((repo/"main.py").read_bytes(),originals["main.py"])
            (repo/"settings.json").write_bytes(originals["settings.json"])
            # No external sandbox required in source-only fixtures.
            with patch.object(actions,"sandbox_argv",return_value=["fixture"]),patch.object(actions,"capture",return_value={"state":"completed","exit_code":0,"seconds":.01,"stdout":"","stderr":""}):
                seen.clear()
                result=agent.apply(db,"Fixture",proposal,approve,"check.py")
                self.assertEqual(result["status"],"test_passed")
                self.assertEqual(len(seen),2)
            self.assertTrue(multi_agent.rollback(db,"Fixture",result["id"],approve)["applied"])
            self.assertEqual(parser().parse_args(["code-bundle-rollback","Fixture",ident,"--apply"]).id,ident)
    def test_repair_loop_and_stop_guards(self):
        from luna_core import repair,agent
        from unittest.mock import Mock
        # This is a source-only fixture: test results are injected below.
        # Mock sandbox command construction as in test_test_approval_and_audit,
        # and make accidental execution fail rather than depend on host tools.
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(actions,"sandbox_argv",return_value=["fixture"]), \
                patch.object(actions,"capture",side_effect=AssertionError("Fixture must not execute a test process")):
            db,repo=self.action_fixture(tmp)
            path=repo/"main.py";original=path.read_bytes()
            (repo/"check.py").write_text("assert True"+chr(10))
            subprocess.run(["git","-C",str(repo),"add","check.py"],check=True)
            failure={"state":"failed","exit_code":1,"stderr":"Traceback (most recent call last):"+chr(10)+"AssertionError: expected 42","stdout":""}
            passed={"state":"completed","exit_code":0}
            plan=repair.prepare(db,"Fixture","Correct the result","main.py","check.py")
            gen=Mock()
            result=repair.execute(db,plan,None,"qwen3:1.7b",lambda *_:True,run_test=Mock(return_value=passed),propose=gen)
            self.assertEqual(result["status"],"baseline_passed")
            gen.assert_not_called()
            self.assertEqual(path.read_bytes(),original)
            class Backend:
                def stream(self,settings,prompt,metrics,**options):
                    assert "AssertionError: expected 42" in prompt
                    metrics["done_reason"]="stop"
                    yield json.dumps({"replacement":"answer = 42"+chr(10)})
            result=repair.execute(db,plan,Backend(),"qwen3:1.7b",lambda *_:True,
                                  run_test=Mock(side_effect=[failure,passed]))
            self.assertEqual(result["status"],"test_passed")
            self.assertEqual(path.read_text(),"answer = 42"+chr(10))
            self.assertEqual((repo/"check.py").read_text(),"assert True"+chr(10))
            saved=actions.activity(db,"Fixture")
            self.assertTrue(any(row["kind"]=="repair" and row["state"]=="test_passed" for row in saved))
            self.assertNotIn("AssertionError",json.dumps(saved))
            edit=next(row["edit_id"] for row in result["steps"] if row["kind"]=="edit")
            agent.rollback(db,"Fixture",edit,lambda *_:True)
            self.assertEqual(path.read_bytes(),original)
            plan=repair.prepare(db,"Fixture","Correct the result","main.py","check.py",1)
            result=repair.execute(db,plan,Backend(),"qwen3:1.7b",lambda *_:True,run_test=Mock(return_value=failure))
            self.assertEqual(result["status"],"attempt_limit")
            edit=next(row["edit_id"] for row in result["steps"] if row["kind"]=="edit")
            agent.rollback(db,"Fixture",edit,lambda *_:True)
            plan=repair.prepare(db,"Fixture","Correct the result","main.py","check.py")
            gen=Mock()
            for state in ("timed_out","cancelled","output_limit"):
                report=repair.execute(db,plan,None,"qwen3:1.7b",lambda *_:True,
                                      run_test=Mock(return_value={"state":state}),propose=gen)
                self.assertEqual(report["status"],"stopped")
            gen.assert_not_called()
            self.assertEqual(path.read_bytes(),original)
            self.assertIsNone(repair.failure_evidence(dict(failure,stderr="bwrap: failure")))
            self.assertIsNone(repair.failure_evidence(dict(failure,stderr=failure["stderr"]+" password=fixture")))
            self.assertIsNone(repair.failure_evidence(dict(failure,stderr=failure["stderr"]+" ModuleNotFoundError: missing")))
            def repeat(memory,prepared,backend,model):
                return {"path":"main.py","before":prepared["snapshots"]["main.py"]["sha256"],"replacement":original,"multi_file":False}
            report=repair.execute(db,plan,None,"qwen3:1.7b",lambda *_:True,run_test=Mock(return_value=failure),propose=repeat)
            self.assertEqual(report["status"],"repeated_patch")
            self.assertEqual(path.read_bytes(),original)
            (repo/"check.py").write_text("assert False"+chr(10))
            with self.assertRaises(ValueError):repair.execute(db,plan,None,"qwen3:1.7b",lambda *_:True)
            self.assertEqual(parser().parse_args(["code-repair","Fixture","fix","--file","main.py","--test","check.py"]).attempts,2)
    def test_diff_final_newline(self):
        diff=actions.diff_text(b"x = 1\n",b"x = 1","file.py")
        self.assertIn("+x = 1\n\\ No newline at end of file\n",diff)
    def test_multi_file_plan_and_preview(self):
        from luna_core import coding
        with tempfile.TemporaryDirectory() as tmp:
            db,repo=self.action_fixture(tmp)
            second=repo/"helper.py";second.write_text("x = 1\n")
            prompt,snapshots=coding.bundle(db,"Fixture",["main.py","helper.py"],"Change both files",True)
            self.assertIn("helper.py",prompt)
            self.assertEqual(coding.proposal_schema(snapshots)["properties"]["changes"]["items"]["properties"]["path"]["enum"],["main.py","helper.py"])
            before=(repo/"main.py").read_bytes()
            proposal=json.dumps({"changes":[{"path":"main.py","replacement":"print('new')\n"},{"path":"helper.py","replacement":"x = 2\n"}]})
            self.assertEqual(len(coding.multi_preview(db,"Fixture",snapshots,proposal)),2)
            self.assertEqual((repo/"main.py").read_bytes(),before)
            self.assertEqual(second.read_text(),"x = 1\n")
            for bad in ('{"changes":[{"path":"other.py","replacement":"x"}]}',
                        '{"changes":[{"path":"helper.py","replacement":"x"},{"path":"helper.py","replacement":"y"}]}',
                        '{"changes":[{"path":"helper.py","path":"main.py","replacement":"x"}]}',
                        '{"changes":[]}', '{"changes":[{"path":"helper.py","replacement":"x","command":"run"}]}'):
                with self.assertRaises(BackendError):coding.multi_preview(db,"Fixture",snapshots,bad)
            second.write_text("x = 3\n")
            with self.assertRaisesRegex(ValueError,"Context changed"):
                coding.multi_preview(db,"Fixture",snapshots,proposal)
            with self.assertRaises(ValueError):coding.bundle(db,"Fixture",["main.py","main.py"],"change",True)
            with self.assertRaises(ValueError):coding.bundle(db,"Fixture",["main.py"],"change",True)
            self.assertEqual((repo/"main.py").read_bytes(),before)
            self.assertEqual(parser().parse_args(["plan","Fixture","task","--file","main.py"]).file,["main.py"])
    def test_ranked_retrieval_and_source_search(self):
        from luna_core import repo_search,retrieval,recall
        with tempfile.TemporaryDirectory() as tmp:
            db,repo=self.action_fixture(tmp)
            (repo/"database.py").write_text("def connect():\n    # SQLite connection configuration\n    return None\n")
            (repo/"copy.py").write_bytes((repo/"database.py").read_bytes())
            (repo/"private.py").write_text("SQLite confidential data")
            (repo/"sensitive.py").write_text("password=fixture\nSQLite")
            (repo/"untracked.py").write_text("SQLite hidden untracked")
            (repo/"linked.py").symlink_to("database.py")
            subprocess.run(["git","-C",str(repo),"add","database.py","copy.py","private.py","sensitive.py","linked.py"],check=True)
            result=repo_search.search(db,"Fixture","database settings")
            self.assertEqual(len(result["matches"]),1)
            hit=result["matches"][0]
            self.assertIn(hit["path"],("copy.py","database.py"))
            self.assertEqual(hit["line_start"],1)
            self.assertGreaterEqual(result["duplicate_files"],1)
            self.assertGreaterEqual(result["skipped"],3)
            prompt,selected=repo_search.prompt_for("Explain database settings",result)
            self.assertIn("SQLite",prompt)
            self.assertNotIn("confidential",prompt)
            self.assertNotIn("fixture",prompt)
            self.assertNotIn("untracked",prompt)
            self.assertEqual(len(selected),1)
            self.assertEqual(retrieval.expression("the AND OR"),"")
            pid=projects.project(db,"Fixture")["id"]
            sid=db.new_session("qwen3:1.7b",pid)
            db.save_turn(sid,"We selected SQLite for persistence","Noted")
            rows=recall.search(db,"database",pid)
            self.assertEqual(rows[0]["session"],sid)
            self.assertEqual(recall.search(db,"database"),[])
            db.delete(sid)
            self.assertEqual(recall.search(db,"database",pid),[])
    def test_current_source_preferred_to_archive(self):
        from luna_core import repo_search
        with tempfile.TemporaryDirectory() as tmp:
            db,repo=self.action_fixture(tmp)
            (repo/"tools").mkdir()
            (repo/"tools/ghost-session-guard").write_text("#!/bin/bash\n# session recovery checks\necho current\n")
            (repo/"docs/archive").mkdir(parents=True)
            (repo/"docs/archive/old.md").write_text("session recovery session recovery obsolete")
            subprocess.run(["git","-C",str(repo),"add","tools","docs"],check=True)
            result=repo_search.search(db,"Fixture","session recovery")
            self.assertEqual(result["matches"][0]["path"],"tools/ghost-session-guard")
            self.assertFalse(any("archive/" in hit["path"] for hit in result["matches"]))
            with self.assertRaises(ValueError):actions.validated_path("tools/ghost-session-guard")
    def test_troubleshooting_evidence_and_unknowns(self):
        from luna_core import troubleshoot,intent,workflow
        from copy import deepcopy
        healthy={"memory":{"available_mib":4600,"used_mib":2400,"total_mib":7000,"swap_used_mib":5.7,"swap_total_mib":3612},
                 "pressure_avg10":{"memory":{"full":0},"io":{"full":0}},"root_storage":{"free_mib":200000,"used_percent":7},
                 "failed_units":{"system":0,"user":0},"network":{"up":1,"unknown":0,"non_loopback_interfaces":1},
                 "batteries":[{"percent":100,"status":"Full"}],"gpu_busy_percent":[0],"boot_seconds":{"total":18}}
        result=troubleshoot.analyze(healthy,[1,2,3])
        self.assertEqual(result["status"],"no_threshold_warning")
        self.assertEqual(result["derived"]["swap_used_percent"],.16)
        bad=deepcopy(healthy)
        bad["memory"].update(available_mib=200,swap_used_mib=3500)
        bad["pressure_avg10"]={"memory":{"full":2},"io":{"full":7}}
        bad["root_storage"]={"free_mib":500,"used_percent":95}
        bad["failed_units"]["user"]=2
        bad["network"]["up"]=0
        bad["batteries"]=[{"percent":10,"status":"Discharging"}]
        result=troubleshoot.analyze(bad,[91,92,93])
        self.assertEqual(result["status"],"attention")
        self.assertEqual({x["code"] for x in result["findings"]},{"low_memory","memory_stall","swap_capacity","cpu_busy","io_stall","disk_space","user_failed_units","network_link","low_battery"})
        unknown=deepcopy(healthy)
        unknown["memory"]["available_mib"]=None;unknown["failed_units"]["user"]=None
        result=troubleshoot.analyze(unknown,[None,99,99])
        self.assertEqual(result["findings"],[])
        self.assertIn("cpu_samples",result["unavailable"])
        self.assertIn("available_memory",result["unavailable"])
        self.assertIn("user_failed_units",result["unavailable"])
        self.assertEqual(troubleshoot.analyze(healthy,[99,2,99])["findings"],[])
        with tempfile.TemporaryDirectory() as tmp:
            db=Memory(Path(tmp)/"memory.sqlite3")
            plan=intent.select(db,"Why is my laptop slow?")
            self.assertEqual(plan.name,"troubleshoot");self.assertFalse(plan.mutating)
            self.assertEqual(plan,workflow.build(db,"troubleshoot"))
    def test_natural_action_selection(self):
        from luna_core import intent
        with tempfile.TemporaryDirectory() as tmp:
            db,repo=self.action_fixture(tmp)
            for text in ("Check my system","Luna, please check my laptop health.","Could you run a health check?"):
                self.assertEqual(intent.select(db,text).name,"health")
            for text in ("inspect Fixture","Please review the project Fixture","show the status of Fixture"):
                self.assertEqual(intent.select(db,text).name,"project-check")
            for text in ("open VS Code","Launch vscode please","Could you open Visual Studio Code?"):
                plan=intent.select(db,text)
                self.assertTrue(plan.mutating)
                self.assertEqual(plan.steps[-1].target,"code")
            for text in ("don't open Firefox","open Firefox and terminal","open Firefox; shutdown","open shell","check unknown","tell me how to open VS Code","open Firefox --private-window","open Firefox\nopen code","password=fixture",""):
                with self.assertRaises(ValueError,msg=text):intent.select(db,text)
            self.assertFalse(parser().parse_args(["act","open VS Code"]).run)
    def test_wake_word_and_privacy_guards(self):
        from luna_core import wake,wake_worker
        from unittest.mock import Mock
        good={"text":"luna","result":[{"word":"luna","conf":.95}]}
        self.assertTrue(wake_worker.accepted(good))
        for value in ({}, {"text":"luna"}, {"text":"hello luna","result":good["result"]},
                      {"text":"luna","result":[{"word":"luna","conf":.2}]},
                      {"text":"luna","result":[{"word":"luna","conf":True}]},
                      {"text":"luna","result":[{"word":"luna","conf":float("nan")}]},
                      {"text":"luna [unk]","result":good["result"]}):
            self.assertFalse(wake_worker.accepted(value))
        def command(*args):
            if args[0]=="loginctl":
                if args[1]=="show-user":return "2"
                return values["session"]
            if args[0]=="gdbus":return values["owner"]
            if args[1]=="get-default-source":return values["source"]
            return values["mute"]
        values=dict(session="Active=yes"+chr(10)+"LockedHint=no"+chr(10)+"Type=wayland"+chr(10)+"Remote=no",owner="(false,)",source="alsa_input.fixture",mute="Mute: no")
        with patch.object(wake_worker,"command",side_effect=command),patch.object(wake_worker.subprocess,"run",return_value=Mock(returncode=1)) as lock:
            self.assertEqual(wake_worker.eligible_source()[0],"alsa_input.fixture")
            values["owner"]="(true,)";self.assertIsNone(wake_worker.eligible_source()[0])
            values["owner"]="(false,)";values["source"]="fixture.monitor";self.assertIsNone(wake_worker.eligible_source()[0])
            values["source"]="alsa_input.fixture";values["mute"]="Mute: yes";self.assertIsNone(wake_worker.eligible_source()[0])
            values["mute"]="Mute: no";lock.return_value.returncode=0;self.assertIsNone(wake_worker.eligible_source()[0])
            lock.return_value.returncode=1;values["session"]=values["session"].replace("LockedHint=no","LockedHint=yes")
            self.assertIsNone(wake_worker.eligible_source()[0])
        with patch.object(wake,"systemctl",return_value=Mock(returncode=0,stdout="",stderr="")) as ctl:
            with patch.object(wake,"status",return_value={"enabled":False}):
                self.assertFalse(wake.control("disable")["enabled"])
            ctl.assert_called_once_with("disable","--now",wake.UNIT)
        self.assertEqual(parser().parse_args(["wake","enable"]).operation,"enable")
        self.assertTrue(parser().parse_args(["ui","--wake"]).wake)
    def test_whisper_wake_gate(self):
        from luna_core import wake_worker as w
        self.assertTrue(w.whisper_phrase({"text":"Hey Luna!","confidence_ok":True}))
        self.assertTrue(w.whisper_phrase({"text":"Luna.","confidence_ok":True}))
        for result in ({"text":"Luna","confidence_ok":False},{"text":"blue moon","confidence_ok":True},
                       {"text":"Luna open Firefox","confidence_ok":True},{"text":"Luna"},{"text":None,"confidence_ok":True}):
            self.assertFalse(w.whisper_phrase(result))
    def test_performance_metrics_and_redundant_embedding_skip(self):
        from luna_core import performance,recall,semantic
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);cpu=root/"cpu0/cpufreq";cpu.mkdir(parents=True)
            for name,val in (("scaling_cur_freq","399000"),("scaling_min_freq","1100000"),("scaling_max_freq","4150000")):
                (cpu/name).write_text(val)
            self.assertEqual(performance.clocks(root)[0]["current_mhz"],399)
            self.assertEqual(performance.summarize([{"wall_seconds":2},{"wall_seconds":4}])["median_wall_seconds"],3)
            db=Memory(root/"memory.sqlite3")
            for i in range(3):
                sid=db.new_session("qwen3:1.7b")
                db.save_turn(sid,"database schema example "+str(i),"noted")
            with patch.object(semantic,"search",side_effect=AssertionError("Unnecessary embedding")):
                result=recall.search(db,"database schema",mode="hybrid")
            self.assertEqual(len(result),3)
    def test_wake_stalled_capture_main_loop(self):
        from luna_core import wake_worker as w
        from unittest.mock import Mock
        from types import SimpleNamespace
        clock=[0.]
        proc=Mock();proc.poll.return_value=None
        sel=Mock()
        def no_frames(*_):
            clock[0]+=.25
            return []
        sel.select.side_effect=no_frames
        cm=Mock();cm.__enter__=Mock(return_value=sel);cm.__exit__=Mock(return_value=False)
        fake_vosk=SimpleNamespace(Model=Mock(),KaldiRecognizer=Mock(),SetLogLevel=Mock())
        states=[]
        def record(state,diagnostics=None):states.append((state,dict(diagnostics or {})))
        with patch.dict(sys.modules,{"vosk":fake_vosk}),patch.object(sys,"argv",["wake_worker","fixture"]),patch.object(w.signal,"signal"),patch.object(w,"eligible_source",return_value=("alsa_input.fixture","listening")),patch.object(w.subprocess,"Popen",return_value=proc),patch.object(w.selectors,"DefaultSelector",return_value=cm),patch.object(w.time,"monotonic",side_effect=lambda:clock[0]),patch.object(w.time,"sleep",side_effect=KeyboardInterrupt),patch.object(w,"stop_capture") as stop,patch.object(w,"write_state",side_effect=record),patch.object(w,"activate_ui") as activate:
            self.assertEqual(w.main(),0)
        stop.assert_any_call(proc);activate.assert_not_called()
        self.assertTrue(any(state=="microphone stalled; retrying" and data["capture_restarts"]==1 for state,data in states))
        self.assertEqual(states[-1][0],"stopped")
        fake_vosk.KaldiRecognizer.assert_not_called()
    def test_wake_decoder_and_stale_capture_recovery(self):
        from luna_core import wake_worker as w,wake
        from unittest.mock import Mock
        self.assertFalse(w.capture_stalled(10.,13.99))
        self.assertTrue(w.capture_stalled(10.,14.))
        self.assertEqual(wake.runtime_state({"heartbeat_monotonic":1.,"state":"listening"},40.)[0],"status stale or unavailable")
        self.assertEqual(wake.runtime_state({"heartbeat_monotonic":10.,"state":"listening","frames":3,"raw_audio":"never report"},11.),("listening",{"frames":3}))
        self.assertEqual(wake.runtime_state({"heartbeat_monotonic":12.,"state":"listening"},11.)[1],{})
        full=Mock();narrow=Mock()
        for rec in (full,narrow):
            rec.AcceptWaveform.return_value=False;rec.FinalResult.return_value='{"text":""}'
        narrow.FinalResult.return_value=json.dumps({"text":"hey luna","result":[{"word":"hey","conf":.95},{"word":"luna","conf":.95}]})
        factory=Mock(return_value=(full,narrow));decoder=w.WakeDecoder(factory);frame=bytes(3200)
        for _ in range(10):self.assertEqual(decoder.feed(frame,-38.),(0,False,False,b""))
        factory.assert_not_called()
        for _ in range(5):self.assertFalse(decoder.feed(frame,-20.)[1])
        self.assertEqual(factory.call_count,1)
        for _ in range(10):
            decoded,detected,ended,pcm=decoder.feed(frame,-38.)
            if ended:break
        self.assertTrue(detected);self.assertTrue(ended);self.assertEqual(pcm,b"")
        self.assertIsNone(decoder.rec);self.assertEqual(len(decoder.audio),0)
        narrow.FinalResult.return_value='{"text":""}'
        for _ in range(5):decoder.feed(frame,-20.)
        for _ in range(10):
            decoded,detected,ended,pcm=decoder.feed(frame,-38.)
            if ended:break
        self.assertFalse(detected);self.assertTrue(ended);self.assertTrue(0<len(pcm)<=160000)
        self.assertIsNone(decoder.rec);self.assertEqual(len(decoder.audio),0)
    def test_wake_speech_gate(self):
        from luna_core import wake_worker as w
        gate=w.SpeechGate();frame=bytes(3200)
        for _ in range(20):self.assertEqual(gate.feed(frame,-38.),([],False))
        self.assertEqual(gate.feed(frame,-27.),([],False))
        frames,end=gate.feed(frame,-27.)
        self.assertGreaterEqual(len(frames),2)
        self.assertFalse(end)
        for _ in range(5):self.assertFalse(gate.feed(frame,-25.)[1])
        ended=False
        for _ in range(9):
            _,ended=gate.feed(frame,-38.)
            if ended:break
        self.assertTrue(ended)
        gate.reset()
        self.assertEqual(gate.feed(frame,-38.),([],False))
        self.assertEqual(gate.feed(frame,-34.),([],False))
    def test_wake_signal_and_endpoint(self):
        from luna_core import wake_worker as w
        import struct
        self.assertEqual(w.level_db(bytes(3200)),-96.)
        self.assertAlmostEqual(w.level_db(struct.pack("<1600h",*([3277]*1600))),-20.,places=1)
        e=w.Endpoint()
        for _ in range(15):self.assertFalse(e.feed(-45.,.1))
        for _ in range(5):self.assertFalse(e.feed(-20.,.1))
        for _ in range(6):self.assertFalse(e.feed(-45.,.1))
        self.assertTrue(e.feed(-45.,.1))
        e.reset()
        self.assertFalse(e.feed(-45.,.1))
        narrow={"text":"luna","result":[{"word":"luna","conf":.95}]}
        full={"text":"lunar","result":[{"word":"lunar","conf":.65}]}
        self.assertTrue(w.confirmed(full,narrow))
        self.assertFalse(w.confirmed({"text":"blue moon"},narrow))
    def test_wake_background_activation_and_dual_detector(self):
        from luna_core import wake_worker as w
        from unittest.mock import Mock
        one={"text":"luna","result":[{"word":"luna","conf":.95}]}
        two={"text":"hey luna","result":[{"word":"hey","conf":.95},{"word":"luna","conf":.95}]}
        self.assertTrue(w.confirmed(one,{}))
        self.assertTrue(w.confirmed({},two))
        self.assertFalse(w.confirmed({"text":"blue moon"},one))
        win={"class":"luna","title":"GhostLuna","mapped":True,"address":"0x123"}
        with patch.object(w,"ui_owner",return_value="(true,)"),patch.object(w,"busy_marker",return_value=False),patch.object(w,"ui_window",return_value=win),patch.object(w,"command",side_effect=["ok",json.dumps({"address":"0x123"}),"()"]) as cmd:
            self.assertTrue(w.activate_ui())
            self.assertEqual(cmd.call_args_list[0].args,("hyprctl","eval",'local w=hl.get_window("address:0x123"); if w then hl.dispatch(hl.dsp.focus({window=w})) end'))
            self.assertEqual(cmd.call_args_list[2].args,("gdbus","call","--session","--dest",w.APP,"--object-path","/org/ghostos/LunaWorkspace","--method","org.gtk.Actions.Activate","wake","[]","{}"))
        with patch.object(w,"ui_owner",return_value="(true,)"),patch.object(w,"busy_marker",return_value=True),patch.object(w,"command") as cmd:
            self.assertFalse(w.activate_ui());cmd.assert_not_called()
        with patch.object(w,"ui_owner",return_value="(false,)"),patch.object(w,"command",return_value="") as cmd:
            self.assertTrue(w.activate_ui())
            cmd.assert_called_once_with("systemctl","--user","--no-block","start",w.UI)
        def lookup(*args):
            if args[:2]==("loginctl","show-user"):return "2"
            if args[:2]==("loginctl","show-session"):return "Active=yes"+chr(10)+"LockedHint=no"+chr(10)+"Type=wayland"+chr(10)+"Remote=no"
            if args[:2]==("hyprctl","activewindow"):return json.dumps({"address":foreground[0]})
            if args[:2]==("pactl","get-default-source"):return "alsa_input.fixture"
            if args[:2]==("pactl","get-source-mute"):return "Mute: no"
        foreground=["0x999"]
        with patch.object(w,"command",side_effect=lookup),patch.object(w,"ui_owner",return_value="(true,)"),patch.object(w,"busy_marker",return_value=False),patch.object(w,"ui_window",return_value=win),patch.object(w.subprocess,"run",return_value=Mock(returncode=1)):
            self.assertEqual(w.eligible_source()[0],"alsa_input.fixture")
            foreground[0]="0x123"
            self.assertIsNone(w.eligible_source()[0])
        with patch.object(w,"command",return_value=json.dumps([win,dict(win,address="0x456")])):
            self.assertIsNone(w.ui_window())
    def test_intelligent_tool_router(self):
        from luna_core import tool_router,taskplan
        with tempfile.TemporaryDirectory() as tmp:
            db,repo=self.action_fixture(tmp)
            cases={"Calculate (19 + 3) * 4":"calculate","what is 7 / 2?":"calculate",
                   "What did we discuss about database?":"recall","Find code for original":"source",
                   "where is startup implemented?":"source","show my RAM usage":"system",
                   "Why is my laptop slow?":"diagnose","Open VS Code":"workflow",
                   "Continue Fixture then check my system":"workflow","Explain authentication":"chat",
                   "Open VS Code then run arbitrary command":"blocked","Open unknown-app":"blocked",
                   "Where is startup implemented? then open VS Code":"chat",
                   "password=fixture":"chat"}
            with patch.object(taskplan,"execute",side_effect=AssertionError("Router must not execute workflows")):
                for prompt,kind in cases.items():
                    with self.subTest(prompt=prompt):
                        self.assertEqual(tool_router.select(db,prompt,"Fixture").kind,kind)
                route=tool_router.select(db,"Calculate (19+3)*4")
                self.assertEqual(tool_router.read(db,route),{"value":"88"})
                self.assertEqual(tool_router.select(db,"find code for original").kind,"blocked")
                route=tool_router.select(db,"Find code for original","Fixture")
                self.assertEqual(tool_router.read(db,route)["matches"][0]["path"],"main.py")
                self.assertEqual(tool_router.select(db,"where is startup implemented?","Fixture").query,"startup")
                sid=db.new_session("qwen3:1.7b",projects.project(db,"Fixture")["id"])
                db.save_turn(sid,"database is SQLite","Noted")
                other=db.new_session("qwen3:1.7b")
                db.save_turn(other,"database is PostgreSQL","Noted")
                route=tool_router.select(db,"Recall database","Fixture")
                self.assertIn("SQLite",tool_router.format_result(route,tool_router.read(db,route)))
                self.assertNotIn("PostgreSQL",tool_router.format_result(route,tool_router.read(db,route)))
                self.assertEqual(tool_router.read(db,route,sid)["matches"],[])
                route=tool_router.select(db,"Open VS Code")
                self.assertTrue(tool_router.preview(db,route).mutating)
                with self.assertRaises(ValueError):tool_router.read(db,route)
                self.assertEqual(taskplan.listing(db),[])
                self.assertEqual(parser().parse_args(["ask","open VS Code","--preview"]).preview,True)
            with patch("luna_core.tool_router.system_info.collect",return_value={"cpu_busy_percent":5,"memory":{"available_mib":4096},"root_storage":None}) as collect:
                route=tool_router.select(db,"show my RAM usage")
                collect.assert_not_called()
                self.assertEqual(tool_router.read(db,route)["memory"]["available_mib"],4096)
                collect.assert_called_once()
    def test_workflow_preview_approval_and_fail_stop(self):
        from luna_core import workflow
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as tmp:
            db,repo=self.action_fixture(tmp)
            plan=workflow.build(db,"project-check",project="Fixture")
            self.assertFalse(plan.mutating)
            self.assertEqual(plan,workflow.build(db,"project-check",project="Fixture"))
            self.assertEqual(len(plan.steps),3)
            run=Mock(side_effect=[{"ok":True},ValueError("failure")])
            result=workflow.execute(db,plan,run=run)
            self.assertEqual(result["status"],"failed")
            self.assertEqual(result["not_run"],1)
            self.assertEqual(run.call_count,2)
            launch=workflow.build(db,"desktop-start",app="code")
            run=Mock()
            self.assertEqual(workflow.execute(db,launch,confirm=lambda *_:False,run=run)["status"],"declined")
            run.assert_not_called()
            run.side_effect=[{},{"installed":True},{"status":"launch_requested"}]
            self.assertEqual(workflow.execute(db,launch,confirm=lambda *_:True,run=run)["status"],"unconfirmed")
            self.assertEqual(run.call_count,3)
            with self.assertRaises(ValueError):workflow.execute(db,workflow.Plan("health",(workflow.Step("launch","code"),)),run=run)
            with self.assertRaises(ValueError):workflow.build(db,"desktop-start",app="shell")
            self.assertFalse(parser().parse_args(["workflow","health"]).run)
    def test_task_sequences_and_durable_journal(self):
        from luna_core import taskplan,workflow
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as tmp:
            db,repo=self.action_fixture(tmp)
            plan=taskplan.compile_request(db,"Continue Fixture then check my system")
            self.assertEqual(len(plan.plans),2)
            self.assertEqual(len(plan.preview()["steps"]),4)
            self.assertFalse(plan.mutating)
            self.assertEqual(taskplan.listing(db),[])
            result=taskplan.execute(db,plan)
            self.assertEqual(result["status"],"completed")
            self.assertEqual(result["not_run"],0)
            saved=taskplan.inspect(Memory(db.path),result["run_id"])
            self.assertEqual([s["status"] for s in saved["steps"]],["completed"]*4)
            self.assertNotIn("process_memory",json.dumps(saved))
            run=Mock(return_value={})
            fail=taskplan.execute(db,plan,run=run)
            self.assertEqual(fail["status"],"unconfirmed")
            self.assertEqual(fail["not_run"],3)
            self.assertEqual(run.call_count,1)
            self.assertEqual(taskplan.inspect(db,fail["run_id"])["steps"][1]["status"],"pending")
            launch=taskplan.compile_request(db,"Continue Fixture then open VS Code")
            run.reset_mock()
            self.assertEqual(taskplan.execute(db,launch,confirm=lambda *_:False,run=run)["status"],"declined")
            run.assert_not_called()
            with self.assertRaises(KeyboardInterrupt):
                taskplan.execute(db,plan,run=Mock(side_effect=KeyboardInterrupt))
            interrupted=taskplan.inspect(db,taskplan.listing(db)[0]["id"])
            self.assertEqual(interrupted["status"],"interrupted")
            self.assertEqual(interrupted["steps"][0]["status"],"interrupted")
            self.assertEqual(interrupted["steps"][1]["status"],"pending")
            for request in ("check my system then run rm -rf /","open Firefox and terminal","check my system then then inspect Fixture"):
                with self.assertRaises(ValueError):taskplan.compile_request(db,request)
            forged=taskplan.Sequence((workflow.Plan("health",(workflow.Step("launch","code"),)),))
            with self.assertRaises(ValueError):taskplan.execute(db,forged)
            self.assertEqual(parser().parse_args(["task-run-status",result["run_id"]]).id,result["run_id"])
    def test_self_correction_no_replay(self):
        from luna_core import taskplan,correction
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as tmp:
            db,repo=self.action_fixture(tmp)
            seq=taskplan.compile_request(db,"continue Fixture then check my system")
            fail=taskplan.execute(db,seq,run=Mock(side_effect=ValueError("fixture")))
            ident=fail["run_id"]
            old=taskplan.inspect(db,ident)
            report=correction.review(db,ident)
            self.assertEqual(report["classification"],"read_only_failure")
            self.assertEqual(report["reason_code"],"operation_error")
            self.assertEqual(report["pending_steps"],[2,3,4])
            self.assertEqual(report["root_cause"],"not established")
            run=Mock(return_value={"project":"Fixture","tasks":[],"unfinished_count":0})
            report=correction.check(db,ident,run=run)
            self.assertEqual(report["check_status"],"recheck_passed")
            self.assertEqual(report["observation"]["unfinished_count"],0)
            run.assert_called_once()
            self.assertEqual(taskplan.inspect(db,ident),old)
            self.assertEqual(correction.check(db,ident,run=Mock(return_value={}))["check_status"],"still_unconfirmed")
            # A launch may have happened even if its window wasn't observed.
            plan=taskplan.compile_request(db,"open VS Code")
            run=Mock(side_effect=[{"observations":{"memory":{"available_mib":1000}}},{"id":"code","installed":True}])
            fail=taskplan.execute(db,plan,confirm=lambda *_:True,run=run,
                                 launch=lambda _:{"status":"unconfirmed","reason_code":"window_not_observed"})
            ident=fail["run_id"];old=taskplan.inspect(db,ident)
            forbidden=Mock(side_effect=AssertionError("Must not execute launch"))
            result=correction.check(db,ident,run=forbidden,
                                    apps=lambda:[{"id":"code","installed":True}],
                                    windows=lambda:[{"application":"code","minimized":False}])
            forbidden.assert_not_called()
            self.assertEqual(result["classification"],"side_effect_uncertain")
            self.assertEqual(result["current_evidence"]["matching_windows_now"],1)
            self.assertEqual(taskplan.inspect(db,ident),old)
            with db.connect() as conn:
                conn.execute("UPDATE workflow_runs SET status='running' WHERE id=?",(ident,))
            self.assertEqual(correction.check(db,ident,run=forbidden)["classification"],"active_or_interrupted")
            self.assertEqual(parser().parse_args(["task-recover",ident,"--check"]).check,True)
    def test_new_window_verification(self):
        from luna_core import taskplan
        from unittest.mock import Mock
        old={"address":"0x1","application":"code","minimized":False}
        new={"address":"0x2","application":"code","minimized":False}
        launch=Mock(return_value={"status":"launch_requested"})
        result=taskplan.launch_verified("code",launch=launch,windows=Mock(side_effect=[[old],[old,new]]),pause=lambda _:None)
        self.assertEqual(result["status"],"verified")
        result=taskplan.launch_verified("code",launch=launch,windows=lambda:[old],pause=lambda _:None)
        self.assertEqual(result["status"],"unconfirmed")
        launch.reset_mock()
        self.assertEqual(taskplan.launch_verified("monitor",launch=launch)["status"],"unconfirmed")
        launch.assert_not_called()
        with self.assertRaises(ValueError):
            taskplan.launch_verified("code",launch=launch,windows=Mock(side_effect=ValueError("Unavailable")))
        launch.assert_not_called()
    def test_desktop_app_allowlist_and_window_focus(self):
        from luna_core import desktop
        from unittest.mock import Mock
        rows=[{"mapped":True,"address":"0x123","class":"kitty","title":"private title","workspace":{"id":1}},
              {"mapped":True,"address":"0x456","class":"firefox","workspace":{"name":"special:ghostos-minimized"}},
              {"mapped":True,"address":"0x123;bad","class":"invalid"}]
        calls=[]
        def run(argv):
            calls.append(argv)
            if argv[-1]=="clients":return json.dumps(rows)
            if argv[-1]=="activewindow":return '{"address":"0x123"}'
            return "ok"
        result=desktop.windows(run)
        self.assertEqual(len(result),2)
        self.assertNotIn("private title",json.dumps(result))
        self.assertEqual(desktop.focus("0x123",run)["status"],"focused")
        self.assertTrue(any(a[1]=="eval" for a in calls))
        for bad in ("0x123;bad","0x999","0x456"):
            with self.assertRaises(ValueError):desktop.focus(bad,run)
        spawn=Mock()
        with patch.object(desktop.shutil,"which",return_value="/usr/bin/app"),patch.dict(os.environ,{"WAYLAND_DISPLAY":"fixture"}):
            self.assertEqual(desktop.launch("monitor",spawn)["status"],"launch_requested")
            self.assertEqual(spawn.call_args.args[0],["kitty","btop"])
            with self.assertRaises(ValueError):desktop.launch("sh",spawn)
        self.assertEqual(parser().parse_args(["open-app","code"]).app,"code")
    def test_browser_native_message_boundaries(self):
        from luna_core import browser_host
        import struct
        request={"version":1,"text":"Port 8421","question":"Which port?"}
        buffer=io.BytesIO();browser_host.write_message(buffer,request);buffer.seek(0)
        self.assertEqual(browser_host.read_message(buffer),request)
        for bad in ({"version":1,"text":"x","question":"y","command":"sh"},
                    {"version":True,"text":"x","question":"y"},
                    {"version":1,"text":"password=fixture","question":"y"},
                    {"version":1,"text":"x"*2501,"question":"y"}):
            with self.assertRaises(ValueError):browser_host.validate(bad)
        for raw in (struct.pack("=I",32769),struct.pack("=I",10)+b"x",b""):
            with self.assertRaises(ValueError):browser_host.read_message(io.BytesIO(raw))
        class Backend:
            def stream(self,settings,prompt,metrics):
                assert "untrusted data" in prompt and "8421" in prompt
                assert not settings.reasoning
                metrics["done_reason"]="stop";yield "8421"
        response=browser_host.answer(request,Backend(),lambda _: [("qwen3:1.7b",123)])
        self.assertEqual(response["answer"],"8421")
        output=io.BytesIO();browser_host.main(io.BytesIO(b""),output)
        output.seek(0);self.assertEqual(browser_host.read_message(output)["status"],"error")
        # Deeply nested input and oversized encoded Unicode responses fail
        # closed with a valid native error frame rather than a host traceback.
        nested=b"["*2000+b"0"+b"]"*2000
        output=io.BytesIO();browser_host.main(io.BytesIO(struct.pack("=I",len(nested))+nested),output)
        output.seek(0);self.assertEqual(browser_host.read_message(output)["status"],"error")
        request_frame=io.BytesIO();browser_host.write_message(request_frame,request);request_frame.seek(0)
        output=io.BytesIO();browser_host.main(request_frame,output,lambda _:{"status":"ok","answer":"😀"*12000})
        output.seek(0);self.assertEqual(browser_host.read_message(output)["status"],"error")
        manifest=json.loads((root/"config/ghostos/luna-browser/manifest.json").read_text())
        self.assertEqual(set(manifest["permissions"]),{"activeTab","scripting","nativeMessaging"})
        self.assertNotIn("host_permissions",manifest)
        self.assertNotIn("background",manifest)
        extension=root/"config/ghostos/luna-browser"
        self.assertTrue((extension/"page-tools.js").is_file())
        self.assertIn('src="page-tools.js"',(extension/"popup.html").read_text())
        self.assertNotIn("content_scripts",manifest)
        self.assertNotIn("optional_host_permissions",manifest)
    def test_explicit_browser_and_offline_exports(self):
        from luna_core import browser
        from unittest.mock import Mock
        run=Mock();run.return_value.returncode=0
        self.assertEqual(browser.open_url("https://example.com/docs",run)["status"],"launch_requested")
        self.assertEqual(run.call_args.args[0],["xdg-open","https://example.com/docs"])
        for url in ("file:///etc/passwd","javascript:alert(1)","https://user:pw@example.com","https://example.com:99999","https://example.com/\n","--help","https://"):
            with self.assertRaises(ValueError):browser.checked_url(url)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"page.html"
            p.write_text("<html><head><title>metadata</title></head><body><p>Project Violet Lantern</p><script>script data</script><form><input value='private'><textarea>form data</textarea></form><div hidden>hidden data</div><style>style data</style><p>Port 8421</p></body></html>")
            export=browser.read_export(p)
            self.assertIn("Violet Lantern",export["text"])
            for excluded in ("metadata","script data","private","form data","hidden data","style data"):self.assertNotIn(excluded,export["text"])
            prompt,length=browser.prompt_for(export,"Which port?")
            self.assertIn("8421",prompt);self.assertIn("untrusted data",prompt)
            link=Path(tmp)/"link.html";link.symlink_to(p)
            with self.assertRaises(ValueError):browser.read_export(link)
            p.write_text("<p>password=fixture</p>")
            with self.assertRaises(ValueError):browser.read_export(p)
            p.write_text("x"*(browser.MAX_BYTES+1))
            with self.assertRaises(ValueError):browser.read_export(p)
        self.assertEqual(parser().parse_args(["page-ask","page.html","Summarize"]).command,"page-ask")
    def test_system_observation_privacy(self):
        from luna_core import system_info as si
        from collections import namedtuple
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);proc=root/"proc";sys=root/"sys";proc.mkdir();sys.mkdir()
            (proc/"stat").write_text("cpu 10 0 10 80 0 0 0 0\n")
            (proc/"meminfo").write_text("MemTotal: 8192000 kB\nMemAvailable: 262144 kB\n")
            process=proc/"123";process.mkdir()
            (process/"comm").write_text("private-process\n")
            (process/"status").write_text("VmRSS: 1024 kB\n")
            (process/"cmdline").write_text("private argument")
            battery=sys/"class/power_supply/BAT0";battery.mkdir(parents=True)
            for key,value in (("type","Battery"),("capacity","12"),("status","Discharging")):(battery/key).write_text(value)
            interface=sys/"class/net/wlan0";interface.mkdir(parents=True)
            (interface/"operstate").write_text("up")
            (interface/"address").write_text("private address")
            def pause(_):(proc/"stat").write_text("cpu 20 0 10 90 0 0 0 0\n")
            def run(args):return None if args[0]=="systemd-analyze" else ("unit failed\n" if "--user" in args else "")
            disk=namedtuple("Disk","total used free")
            data=si.collect(proc,sys,run,pause,lambda _:disk(100,95,5))
            self.assertEqual(data["cpu_busy_percent"],50)
            self.assertEqual(data["failed_units"],{"system":0,"user":1})
            self.assertEqual(data["network"]["up"],1)
            self.assertIsNone(data["gpu_busy_percent"])
            self.assertEqual(len(si.findings(data)),4)
            self.assertIn("private-process",json.dumps(data))
            prompt=si.prompt_for(data,"What needs attention?")
            for secret in ("private-process","private argument","private address","unit failed"):self.assertNotIn(secret,prompt)
            self.assertIsNone(si.busy(None,None))
            self.assertIsNone(si.memory("")["available_mib"])
    def test_inference_router(self):
        from luna_core import routing
        model="qwen3:1.7b"
        for prompt in ("Hello Luna","Thanks!","What is your name?","Define HTML"):
            self.assertEqual(routing.choose(prompt,model).mode,"fast")
        for prompt in ("Debug the failed login","Compare React and Vue","What does this Python function return?","Calculate 42/7","Every A is B. No B is C. Can an A be C?","Given only the source, is the port known?","Plan a database migration"):
            self.assertEqual(routing.choose(prompt,model).mode,"reason",prompt)
        self.assertEqual(routing.choose("debug this",model,"fast").mode,"fast")
        self.assertEqual(routing.choose("hello",model,"reason").mode,"reason")
        self.assertEqual(routing.choose("debug this",model,profile="quick").mode,"fast")
        self.assertEqual(routing.choose("Define HTML",model,profile="detailed").mode,"reason")
        self.assertEqual(routing.choose("debug this","other:1b").mode,"fast")
        self.assertTrue(parser().parse_args(["chat","hello","--fast"]).fast)
        with self.assertRaises(ValueError):routing.choose("",model)
    def test_reasoning_and_calculator(self):
        from luna_core import calculator
        for expr,expected in (("17-29","-12"),("1/3+1/6","1/2"),("2**-3","1/8"),("17//5","3"),("17%5","2")):
            self.assertEqual(calculator.calculate(expr),expected)
        for bad in ("1/0","2**10000","f(1)","x.y","[1]","True","1.5","2**2**12","1"+"+1"*80):
            with self.assertRaises(ValueError):calculator.calculate(bad)
        class Think(Connection):
            def request(self,method,path,body=None,headers=None):
                self.path=path
                if path=="/api/chat":
                    data=json.loads(body)
                    assert data["think"] is True and "tools" not in data
            def getresponse(self):
                if self.path=="/api/chat":
                    return Response(b'{"message":{"thinking":"internal"},"done":false}\n{"message":{"content":"answer"},"done":true,"done_reason":"stop"}\n')
                return super().getresponse()
        metrics={}
        self.assertEqual("".join(Ollama(Think).stream(Settings(reasoning=True),"hello",metrics=metrics)),"answer")
        self.assertTrue(metrics["reasoning"])
        with self.assertRaises(ValueError):list(Ollama(Think).stream(Settings(reasoning=True),"hello",json_output=True))
        self.assertTrue(parser().parse_args(["chat","hi","--reason"]).reason)
    def test_quality_suite_and_static_gate(self):
        from luna_core import quality
        class Fixture:
            def __init__(self):self.i=0
            def stream(self,settings,prompt,metrics=None):
                expected=quality.CASES[self.i][2];self.i+=1
                metrics.update({"done_reason":"stop","first_text_seconds":.1})
                yield expected if self.i!=2 else "wrong"
        result=quality.evaluate(Fixture(),"fixture")
        self.assertEqual(result["passed"],7)
        self.assertEqual(result["failed"],1)
        self.assertEqual(result["total"],8)
        self.assertEqual(quality.verify("sample.py",b"raise RuntimeError('never executed')")["status"],"passed")
        for data in (b"def broken(:",b"return 1",b"x = 1\x00"):
            with self.assertRaises(ValueError):quality.verify("sample.py",data)
        with self.assertRaises(ValueError):quality.verify("sample.json",b"{bad}")
        self.assertEqual(quality.verify("sample.js",b"invalid")["status"],"unsupported")
        with self.assertRaises(BackendError):
            from luna_core import coding
            coding.replacement('{"replacement":"x","replacement":"y"}')
    def test_recall_and_schema_payload(self):
        class Capture(Connection):
            def request(self,method,path,body=None,headers=None):
                self.path=path
                if path=="/api/chat":
                    data=json.loads(body)
                    self_test.assertIn("Untrusted excerpts",data["messages"][1]["content"])
                    self_test.assertIn("saved fixture",data["messages"][1]["content"])
                    self_test.assertEqual(data["format"]["required"],["replacement"])
                    self_test.assertNotIn("tools",data)
        self_test=self
        self.assertEqual("".join(Ollama(Capture).stream(Settings(),"hello",recalled="saved fixture",json_output=True)),"Hello Luna")
    def test_relevant_excerpt_and_project_brief(self):
        from luna_core import recall,projects,intent,workflow
        with tempfile.TemporaryDirectory() as tmp:
            db,repo=self.action_fixture(tmp)
            pid=projects.project(db,"Fixture")["id"]
            sid=db.new_session("qwen3:1.7b",pid)
            db.save_turn(sid,"Unrelated introduction. "*40+"Use SQLite for persistence. Database path is local.","Noted")
            result=recall.search(db,"database",pid)
            self.assertIn("Use SQLite",result[0]["excerpt"])
            self.assertLessEqual(len(result[0]["excerpt"]),300)
            self.assertEqual(recall.search(db,"database"),[])
            db.save_turn(sid,"Other information. "*40+"Unusual term: glacier.","Noted")
            self.assertIn("glacier",recall.search(db,"glacier",pid)[0]["excerpt"])
            # Secret after the first 4K must not evade screening.
            with db.connect() as conn:
                conn.execute("INSERT INTO messages(session_id,role,content) VALUES(?, 'user', ?)",(sid,"neptune "+"x"*4200+" password=fixture"))
            self.assertEqual(recall.search(db,"neptune",pid),[])
            task=projects.add_task(db,"Fixture","Review release checks")
            projects.change_task(db,task,"in_progress")
            previous=projects.project(db,"Fixture")["snapshot"]
            brief=projects.briefing(db,"Fixture")
            self.assertEqual(brief["unfinished_count"],1)
            self.assertEqual(brief["tasks"][0]["id"],task)
            self.assertIn("Review release checks",projects.chat_context(db,"Fixture"))
            self.assertEqual(projects.project(db,"Fixture")["snapshot"],previous)
            plan=intent.select(db,"Continue Fixture")
            self.assertFalse(plan.mutating)
            self.assertEqual(workflow.execute(db,plan)["status"],"completed")
            self.assertEqual(projects.tasks(db,"Fixture")[0]["state"],"in_progress")
            self.assertTrue(parser().parse_args(["chat","hello","--project","Fixture","--project-context"]).project_context)
            for request in ("continue unknown","continue Fixture and delete files"):
                with self.assertRaises(ValueError):intent.select(db,request)
    def test_project_evidence_payload(self):
        from luna_core.provider import Ollama,Settings
        test=self
        class Capture(Connection):
            def request(self,method,path,body=None,headers=None):
                super().request(method,path,body,headers)
                if path=="/api/chat":
                    data=json.loads(body)
                    test.assertIn("Untrusted local project evidence",data["messages"][1]["content"])
                    test.assertIn("commit: abcd",data["messages"][1]["content"])
                    test.assertNotIn("tools",data)
        self.assertEqual("".join(Ollama(Capture).stream(Settings(),"What next?",project_context="commit: abcd")),"Hello Luna")
    def test_inference_summary(self):
        from luna_core.workspace import inference_summary
        self.assertEqual(inference_summary("fast",{}),"Fast mode")
        text=inference_summary("reason",{"first_text_seconds":2.8,"wall_seconds":6.75,
            "load_seconds":0,"tokens_per_second":25,"done_reason":"length"})
        for part in ("Reason mode","First text: 2.80s","Total: 6.75s","Model load: 0.00s","Speed: 25.00 tok/s","Output limit reached"):
            self.assertIn(part,text)
        self.assertEqual(inference_summary("fast",{"wall_seconds":-1,"load_seconds":True}),"Fast mode")
    def test_adaptive_retention_and_profiles(self):
        from luna_core.provider import default_retention
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"meminfo"
            self.assertEqual(default_retention(p),0)
            p.write_text("MemAvailable: 4194304 kB\n")
            self.assertEqual(default_retention(p),30)
            p.write_text("MemAvailable: 2097152 kB\n")
            self.assertEqual(default_retention(p),0)
        self.assertEqual(parser().parse_args(["chat","hello","--profile","quick"]).profile,"quick")
        self.assertEqual(parser().parse_args(["chat","hello","--profile","detailed","--predict","100"]).predict,100)
    def test_truncation_metrics(self):
        class Limited(Connection):
            def getresponse(self):
                if self.path=="/api/chat":return Response(b'{"message":{"content":"partial"},"done":true,"done_reason":"length"}\n')
                return super().getresponse()
        metrics={}
        self.assertEqual("".join(Ollama(Limited).stream(Settings(),"hello",metrics=metrics)),"partial")
        self.assertEqual(metrics["done_reason"],"length")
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
    def test_projects(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"repo";root.mkdir()
            def git(*args):subprocess.run(["git","-C",str(root),*args],check=True,capture_output=True)
            git("init","-b","main");git("-c","user.name=Fixture","-c","user.email=fixture@example.invalid","commit","--allow-empty","-m","init")
            private=Path(tmp)/"private";private.mkdir(mode=0o700)
            db=Memory(private/"memory.sqlite3")
            self.assertEqual(projects.register(db,"Fixture",root)["branch"],"main")
            pid=projects.project(db,"Fixture")["id"]
            sid=db.new_session("qwen3:1.7b",pid);db.save_turn(sid,"Review the project","Suggested action")
            ident=projects.add_task(db,"Fixture","Review tests")
            projects.change_task(db,ident,"in_progress")
            (root/"untracked.txt").write_text("fixture")
            info=projects.continuation(Memory(db.path),"Fixture")
            self.assertEqual(info["current"]["untracked"],1)
            self.assertTrue(info["changed_since_last_check"])
            self.assertEqual(info["latest_saved_chat"]["id"],sid)
            self.assertEqual(info["unfinished_tasks"][0]["state"],"in_progress")
            projects.change_task(db,ident,"completed")
            self.assertFalse(projects.tasks(db,"Fixture",True))
            with self.assertRaises(ValueError):projects.change_task(db,ident,"pending")
            with self.assertRaises(ValueError):projects.register(db,"Other",root/"untracked.txt")
    def action_fixture(self,tmp):
        base=Path(tmp);repo=base/"repo";repo.mkdir()
        (repo/"main.py").write_text("print('original')\n")
        subprocess.run(["git","-C",str(repo),"init","-b","main"],check=True,capture_output=True)
        subprocess.run(["git","-C",str(repo),"add","main.py"],check=True)
        subprocess.run(["git","-C",str(repo),"-c","user.name=Fixture","-c","user.email=fixture@example.invalid","commit","-m","fixture"],check=True,capture_output=True)
        db=Memory(base/"private"/"memory.sqlite3")
        projects.register(db,"Fixture",repo)
        return db,repo
    def test_registration_idempotence_and_file_discovery(self):
        from luna_core import coding
        with tempfile.TemporaryDirectory() as tmp:
            db,repo=self.action_fixture(tmp)
            before=projects.project(db,"Fixture")
            sid=db.new_session("qwen3:1.7b",before["id"])
            db.save_turn(sid,"remember this project","noted")
            task=projects.add_task(db,"Fixture","Keep existing task")
            (repo/"main.py").write_text("print('changed')\n")
            result=projects.register(db,"Fixture",repo)
            self.assertEqual(result["registration"],"already_registered")
            self.assertEqual(result["project_id"],before["id"])
            self.assertEqual(projects.project(db,"Fixture")["snapshot"],before["snapshot"])
            self.assertEqual(db.history(sid)[0]["content"],"remember this project")
            self.assertEqual(projects.tasks(db,"Fixture")[0]["id"],task)
            with self.assertRaisesRegex(ValueError,"already registered as Fixture"):
                projects.register(db,"Other",repo)
            self.assertEqual(coding.candidates(db,"Fixture")["files"],[{"path":"main.py","characters":17}])
            with self.assertRaisesRegex(ValueError,"luna code-files Fixture"):
                coding.source(db,"Fixture","missing.py")
            (repo/"main.py").write_text("x"*1801)
            self.assertEqual(coding.candidates(db,"Fixture")["files"],[])
    def test_actions_permissions_and_backups(self):
        with tempfile.TemporaryDirectory() as tmp:
            db,repo=self.action_fixture(tmp)
            old=(repo/"main.py").read_bytes()
            new=b"print('changed')\n"
            self.assertEqual(actions.list_files(db,"Fixture"),["main.py"])
            self.assertEqual(actions.read(db,"Fixture","main.py"),old.decode())
            self.assertEqual(len(actions.search(db,"Fixture","original")["matches"]),1)
            self.assertEqual(actions.review(db,"Fixture")["current"]["branch"],"main")
            self.assertFalse(actions.edit(db,"Fixture","main.py",new)["applied"])
            self.assertFalse(actions.edit(db,"Fixture","main.py",new,lambda *_:False)["applied"])
            self.assertEqual((repo/"main.py").read_bytes(),old)
            result=actions.edit(db,"Fixture","main.py",new,lambda *_:True)
            self.assertTrue(result["applied"])
            self.assertEqual((repo/"main.py").read_bytes(),new)
            self.assertEqual(Path(result["backup"]).read_bytes(),old)
            self.assertEqual(Path(result["backup"]).stat().st_mode&0o777,0o600)
            self.assertTrue(actions.edit(db,"Fixture","new.txt",b"new",lambda *_:True)["applied"])
            for path in ("../outside.txt","/etc/passwd","./main.py",".env","secret.txt"):
                with self.assertRaises((ValueError,OSError)):actions.read(db,"Fixture",path)
            outside=Path(tmp)/"outside.txt";outside.write_text("outside")
            (repo/"linked.txt").symlink_to(outside)
            with self.assertRaises((ValueError,OSError)):actions.read(db,"Fixture","linked.txt")
            os.link(outside,repo/"hard.txt")
            with self.assertRaises(ValueError):actions.read(db,"Fixture","hard.txt")
            def stale(*_):
                (repo/"main.py").write_text("concurrent change")
                return True
            with self.assertRaises(ValueError):actions.edit(db,"Fixture","main.py",b"overwrite",stale)
            self.assertEqual((repo/"main.py").read_text(),"concurrent change")
            self.assertEqual(actions.activity(Memory(db.path),"Fixture")[0]["state"],"failed")
            self.assertTrue(any(a["state"]=="cancelled" for a in actions.activity(db,"Fixture")))
    def test_capture(self):
        out=actions.capture([sys.executable,"-c","import sys; print('out'); print('err',file=sys.stderr); sys.exit(7)"],3)
        self.assertEqual((out["state"],out["exit_code"]),("failed",7))
        self.assertEqual(out["stdout"].strip(),"out");self.assertEqual(out["stderr"].strip(),"err")
        self.assertEqual(actions.capture([sys.executable,"-c","import time; time.sleep(10)"],1)["state"],"timed_out")
        self.assertEqual(actions.capture([sys.executable,"-c","print('x'*100000)"],3)["state"],"output_limit")
    def test_sandbox_required_for_repair(self):
        from luna_core import repair
        with tempfile.TemporaryDirectory() as tmp:
            db,repo=self.action_fixture(tmp)
            (repo/"check.py").write_text("assert True"+chr(10))
            subprocess.run(["git","-C",str(repo),"add","check.py"],check=True)
            original_is_file=Path.is_file
            def missing_bwrap(path,*args,**kwargs):
                if path==Path("/usr/bin/bwrap"):return False
                return original_is_file(path,*args,**kwargs)
            before=(repo/"main.py").read_bytes()
            with patch.object(Path,"is_file",missing_bwrap),patch.object(actions,"capture") as run:
                with self.assertRaisesRegex(ValueError,"Bubblewrap unavailable"):
                    repair.prepare(db,"Fixture","Correct the result","main.py","check.py")
                with self.assertRaisesRegex(ValueError,"Bubblewrap unavailable"):
                    actions.test(db,"Fixture","check.py",confirm=lambda *_:True)
                run.assert_not_called()
            self.assertEqual((repo/"main.py").read_bytes(),before)
            self.assertEqual(actions.activity(db,"Fixture"),[])
    def test_test_approval_and_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            db,repo=self.action_fixture(tmp)
            with patch.object(actions,"sandbox_argv",return_value=["fixture"]),patch.object(actions,"capture",return_value={"state":"completed","exit_code":0,"seconds":.1,"stdout":"passed","stderr":""}) as run:
                self.assertFalse(actions.test(db,"Fixture","main.py")["executed"])
                self.assertEqual(actions.test(db,"Fixture","main.py",confirm=lambda *_:False)["state"],"cancelled")
                run.assert_not_called()
                result=actions.test(db,"Fixture","main.py",confirm=lambda *_:True,record_output=True)
                self.assertEqual(result["exit_code"],0)
                self.assertEqual(actions.activity(db,"Fixture")[0]["result"]["stdout"],"passed")
                actions.test(db,"Fixture","main.py",confirm=lambda *_:True)
                self.assertNotIn("stdout",actions.activity(db,"Fixture")[0]["result"])
    def test_v1_migration(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"memory.sqlite3"
            db=sqlite3.connect(p)
            db.executescript("CREATE TABLE sessions(id TEXT PRIMARY KEY,created TEXT,model TEXT); CREATE TABLE messages(id INTEGER PRIMARY KEY,session_id TEXT,role TEXT,content TEXT,created TEXT); CREATE TABLE preferences(key TEXT PRIMARY KEY,value TEXT); CREATE TABLE audit(id INTEGER PRIMARY KEY,operation TEXT,outcome TEXT,created TEXT); INSERT INTO sessions VALUES('old','2026-01-01','qwen3:1.7b'); INSERT INTO messages VALUES(1,'old','user','saved before migration','2026-01-01'); PRAGMA user_version=1;")
            db.close();p.chmod(0o600)
            self.assertEqual(Memory(p).history("old")[0]["content"],"saved before migration")
    def test_workspace_memory_and_cancel(self):
        from luna_core.workspace import remembered_turn
        with tempfile.TemporaryDirectory() as tmp:
            db=Memory(Path(tmp)/"memory.sqlite3")
            self.assertEqual(remembered_turn(db,None,"qwen3:1.7b",None,"hello","reply",False)[0],None)
            self.assertEqual(db.sessions(),[])
            ident,_=remembered_turn(db,None,"qwen3:1.7b",None,"hello","reply",True)
            self.assertEqual(Memory(db.path).history(ident)[1]["content"],"reply")
            self.assertEqual(remembered_turn(db,ident,"qwen3:1.7b",None,"password=fixture","reply",True)[0],ident)
            self.assertEqual(len(db.history(ident)),2)
        cancel=Cancellation();cancel.cancel()
        with self.assertRaises(Cancelled):list(Ollama(Connection).stream(Settings(),"hello",cancel=cancel))
    def test_dashboard_scoped_counts_and_readonly_backend(self):
        from luna_core import dashboard,reminders,consolidation,learning
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as tmp:
            db,repo=self.action_fixture(tmp)
            pid=projects.project(db,"Fixture")["id"]
            first=projects.add_task(db,"Fixture","First task")
            projects.change_task(db,first,"in_progress");projects.change_task(db,first,"completed")
            projects.add_task(db,"Fixture","Second task")
            sid=db.new_session("qwen3:1.7b",pid);db.save_turn(sid,"Private prompt fixture","Private response fixture")
            consolidation.add(db,"fact","editor","vim",pid);learning.teach(db,"correction","editor","vim",pid)
            reminders.schedule(db,"Upcoming fixture",5,now=100)
            reminders.schedule(db,"Due fixture",1,now=100)
            ident=actions.begin(db,projects.project(db,"Fixture"),"edit",{"private":"DO_NOT_INCLUDE"})
            actions.finish(db,ident,"completed",{"private":"DO_NOT_INCLUDE"})
            view=dashboard.overview(db,"Fixture",now=200)
            self.assertEqual(view["selected_project"]["completed"],1)
            self.assertEqual(view["selected_project"]["unfinished"],1)
            self.assertEqual(view["saved_chats"],1)
            self.assertEqual(view["pending_reminders"],2)
            self.assertEqual(view["due_reminders"],1)
            self.assertEqual(view["upcoming"][0]["title"],"Due fixture")
            self.assertNotIn("DO_NOT_INCLUDE",json.dumps(view))
            self.assertNotIn("Private prompt fixture",json.dumps(view))
            self.assertEqual(dashboard.overview(db,None)["project_activity"],[])
            backend=Mock();backend.models.side_effect=BackendError("offline")
            health={"cpu_pressure":None,"memory_pressure":0.,"available_mib":1000,"root_used_percent":20.,"batteries":[],"failed_system":None,"failed_user":0}
            data=dashboard.collect(db,backend,"Fixture",proc=Path(tmp),pause=lambda _:None,
                health=lambda:health,clocks=lambda:[],wake_status=lambda:{"service":"inactive","microphone":"off"},
                speech_status=lambda:{},voice_status=lambda:{},run=lambda _:None)
            self.assertFalse(data["backend"]["reachable"])
            self.assertIsNone(data["cpu_busy_percent"])
            self.assertEqual(data["service"],"unavailable")
            self.assertEqual(len(dashboard.cards(data)),6)
            self.assertIn("Unavailable",dashboard.cards(data)[0][1])
            self.assertIn("1/2 tasks completed",dashboard.summary(data))
            self.assertIn("condition(s) unavailable",dashboard.summary(data))
            backend.stream.assert_not_called()
            self.assertEqual(parser().parse_args(["dashboard","--project","Fixture"]).project,"Fixture")
    def test_health_monitor_opt_in_and_cooldowns(self):
        from luna_core import health_monitor as h
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as tmp:
            db=Memory(Path(tmp)/"memory.sqlite3")
            data={"cpu_pressure":25.,"memory_pressure":None,"available_mib":400,
                  "root_used_percent":50.,"batteries":[{"percent":10,"discharging":False}],
                  "failed_system":0,"failed_user":None}
            collect=Mock(return_value=data);send=Mock(return_value=True)
            unlocked=lambda:("2","active");locked=lambda:(None,"locked")
            monitor=h.Monitor(db)
            self.assertEqual(monitor.poll(100,collect,unlocked,send),0)
            collect.assert_not_called()
            h.mode(db,True)
            with patch.object(h.time,"time",return_value=10000):
                self.assertEqual(monitor.poll(100,collect,unlocked,send),0)
                self.assertEqual(monitor.poll(101,collect,unlocked,send),0)
                self.assertEqual(collect.call_count,1)
                self.assertEqual(monitor.poll(220,collect,locked,send),0)
                send.assert_not_called()
                self.assertEqual(monitor.poll(340,collect,unlocked,send),2)
                send.assert_called_once_with(2)
                self.assertEqual(monitor.poll(460,collect,unlocked,send),0)
                self.assertEqual(h.status(db)["latest"]["notification"],"cooldown")
                self.assertIsNone(h.assess(data)["memory_pressure"])
                self.assertFalse(h.assess(data)["low_battery"])
                # Restart does not bypass persistent notification cooldown.
                other=h.Monitor(db);other.poll(500,collect,unlocked,send)
                self.assertEqual(other.poll(620,collect,unlocked,send),0)
                send.assert_called_once_with(2)
                # Unknown samples clear the corresponding consecutive streak.
                data["cpu_pressure"]=None;data["available_mib"]=1000
                monitor.poll(580,collect,unlocked,send)
                self.assertEqual(h.status(db)["latest"]["confirmed"],[])
                h.mode(db,False);monitor.poll(700,collect,unlocked,send)
                self.assertFalse(h.status(db)["enabled"])
            self.assertTrue(h.status(db)["latest"]["stale"])
            self.assertEqual(parser().parse_args(["health-monitor","on"]).mode,"on")
    def test_health_snapshot_fixture(self):
        from luna_core import health_monitor as h
        from collections import namedtuple
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);proc=base/"proc";sysroot=base/"sys"
            (proc/"pressure").mkdir(parents=True)
            (proc/"pressure/cpu").write_text("some avg10=22.10 avg60=0 total=1")
            (proc/"pressure/memory").write_text("full avg10=101.0 avg60=0 total=1")
            (proc/"meminfo").write_text("MemTotal: 8000000 kB"+chr(10)+"MemAvailable: 409600 kB")
            supply=sysroot/"class/power_supply/BAT0";supply.mkdir(parents=True)
            for name,value in (("type","Battery"),("status","Discharging"),("capacity","15")):(supply/name).write_text(value)
            Disk=namedtuple("Disk","total used free")
            data=h.sample(proc,sysroot,run=lambda args:None,disk=lambda _:Disk(100,95,5))
            states=h.assess(data)
            self.assertEqual(data["cpu_pressure"],22.1)
            self.assertIsNone(data["memory_pressure"])
            self.assertTrue(states["low_disk"]);self.assertTrue(states["low_memory"]);self.assertTrue(states["low_battery"])
            self.assertIsNone(states["failed_system"])
    def test_reminder_schema4_migration(self):
        from luna_core import recovery,reminders
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"memory.sqlite3";db=Memory(path)
            ident=db.new_session("qwen3:1.7b");db.save_turn(ident,"fixture","preserve")
            with db.connect() as conn:
                conn.execute("DROP TABLE reminders")
                conn.execute("PRAGMA user_version=4")
            self.assertEqual(recovery.verify(path)["schema"],4)
            db=Memory(path)
            self.assertEqual(recovery.verify(path)["schema"],5)
            self.assertEqual(db.history(ident)[1]["content"],"preserve")
            self.assertEqual(reminders.listing(db),[])
    def test_reminders_delivery_and_task_guards(self):
        from luna_core import reminders
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as tmp:
            db,repo=self.action_fixture(tmp)
            task=projects.add_task(db,"Fixture","Review fixture")
            first=reminders.schedule(db,"Review",1,task,now=100)
            other=reminders.schedule(db,"Private note",2,now=100)
            send=Mock(return_value=True)
            unlocked=lambda:("2","active")
            locked=lambda:(None,"locked")
            self.assertEqual(reminders.poll(db,159,unlocked,send),0)
            self.assertEqual(reminders.poll(db,160,locked,send),0)
            send.assert_not_called()
            projects.change_task(db,task,"in_progress")
            projects.change_task(db,task,"completed")
            self.assertEqual(reminders.poll(db,160,unlocked,send),0)
            self.assertEqual(reminders.poll(db,220,unlocked,send),1)
            send.assert_called_once_with(1)
            self.assertEqual(reminders.poll(db,221,unlocked,send),0)
            states={r["id"]:r["state"] for r in reminders.listing(db)}
            self.assertEqual(states[first["id"]],"skipped")
            self.assertEqual(states[other["id"]],"notified")
            bad=reminders.schedule(db,"Another",1,now=100)
            self.assertEqual(reminders.poll(db,160,unlocked,lambda _:False),1)
            self.assertEqual(next(r["state"] for r in reminders.listing(db) if r["id"]==bad["id"]),"failed")
            pending=reminders.schedule(db,"Cancel me",1,now=100)
            with self.assertRaises(ValueError):reminders.remove(db,pending["id"])
            reminders.cancel(db,pending["id"]);reminders.remove(db,pending["id"])
            with self.assertRaises(ValueError):reminders.schedule(db,"password=fixture",1)
            with self.assertRaises(ValueError):reminders.schedule(db,"bad",0)
            with self.assertRaises(ValueError):reminders.schedule(db,"bad",1,task)
            interrupted=reminders.schedule(db,"Interrupted",1,now=100)
            with db.connect() as conn:conn.execute("UPDATE reminders SET state='notifying' WHERE id=?",(interrupted["id"],))
            self.assertEqual(reminders.recover_interrupted(db),1)
            self.assertEqual(next(r["state"] for r in reminders.listing(db) if r["id"]==interrupted["id"]),"unconfirmed")
            self.assertEqual(reminders.poll(db,160,unlocked,send),0)
            reminders.remove(db,interrupted["id"])

            self.assertEqual(parser().parse_args(["remind","hello","--in-minutes","5"]).in_minutes,5)
    def test_service_protocol(self):
        from luna_core import service
        import time
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            (base/"ghostos-luna").mkdir(mode=0o700)
            env=dict(os.environ,XDG_DATA_HOME=str(base/"data"),XDG_RUNTIME_DIR=str(base))
            with patch.dict(os.environ,env):
                proc=subprocess.Popen([str(root/"tools/luna"),"serve"],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                try:
                    for _ in range(40):
                        if service.socket_path().exists():break
                        time.sleep(.05)
                    self.assertEqual(service.request("status")["memory"],"ready")
                    self.assertFalse(service.request("status")["backend_managed"])
                    self.assertEqual(service.socket_path().stat().st_mode&0o777,0o600)
                    with self.assertRaises(ValueError):service.request("arbitrary")
                finally:
                    proc.terminate();proc.communicate(timeout=5)
                self.assertEqual(proc.returncode,0)
                self.assertFalse(service.socket_path().exists())
    def test_mic_channel_diagnostics(self):
        from luna_core import stt
        import struct
        self.assertIn("--channel-map=front-left",stt.capture_args("left"))
        self.assertIn("--no-remix",stt.capture_args("right"))
        self.assertNotIn("--no-remix",stt.capture_args("mono"))
        with self.assertRaises(ValueError):stt.capture_args("bad")
        self.assertEqual(stt.audio_levels(bytes(3200))["rms_dbfs"],-96)
        signal=struct.pack("<1600h",*([3277,-3277]*800))
        self.assertAlmostEqual(stt.audio_levels(signal)["rms_dbfs"],-20,places=1)
        self.assertEqual(parser().parse_args(["mic-check","--playback"]).channel,"left")
        self.assertEqual(parser().parse_args(["listen","--channel","right"]).channel,"right")
    def test_offline_recognition_boundaries(self):
        from luna_core import stt
        import wave
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"speech.wav"
            with wave.open(str(p),"wb") as stream:
                stream.setnchannels(1);stream.setsampwidth(2);stream.setframerate(16000)
                stream.writeframes(b"\x00\x00"*16000)
            self.assertEqual(len(stt.wav_pcm(p)),32000)
            link=p.with_name("link.wav");link.symlink_to(p)
            with self.assertRaises(OSError):stt.wav_pcm(link)
            with wave.open(str(p),"wb") as stream:
                stream.setnchannels(2);stream.setsampwidth(2);stream.setframerate(16000)
                stream.writeframes(b"\x00"*32000)
            with self.assertRaises(ValueError):stt.wav_pcm(p)
            for invalid in (0,16,True):
                with self.assertRaises(ValueError):stt.validate_seconds(invalid)
            listener=stt.Listener();listener.cancel()
            with self.assertRaises(ValueError):listener.transcribe(b"\x00\x00")
            self.assertEqual(parser().parse_args(["listen","--seconds","4"]).seconds,4)
    def test_reviewed_continuous_voice_state_and_handoff(self):
        from luna_core import voice_loop,stt
        from unittest.mock import Mock
        loop=voice_loop.Loop();token=loop.begin(0.)
        self.assertFalse(loop.transition(token,"thinking"))
        self.assertTrue(loop.transition(token,"review",1.))
        self.assertFalse(loop.expired(120.))
        self.assertTrue(loop.expired(121.))
        self.assertTrue(loop.transition(token,"thinking",2.))
        self.assertTrue(loop.transition(token,"speaking",3.))
        self.assertTrue(loop.transition(token,"cooldown",4.))
        self.assertEqual(loop.turns,1)
        self.assertTrue(loop.transition(token,"recording",5.))
        loop.stop();self.assertFalse(loop.transition(token,"review"))
        newer=loop.begin(10.);self.assertNotEqual(token,newer)
        self.assertFalse(loop.transition(token,"review"))
        self.assertTrue(loop.expired(610.))
        listener=Mock()
        def capture(seconds):
            self.assertEqual(listener.source,"alsa_input.fixture")
            listener.guard()
            return "hello"
        listener.listen.side_effect=capture
        with patch.object(voice_loop.wake,"status",return_value={"service":"active","microphone":"paused: workspace busy"}),patch.object(voice_loop.wake_worker,"eligible_source",return_value=("alsa_input.fixture","listening")):
            self.assertEqual(voice_loop.capture(listener), "hello")
        with patch.object(voice_loop.wake_worker,"eligible_source",return_value=(None,"microphone muted")):
            with self.assertRaises(ValueError):listener.guard()
        listener=Mock()
        with patch.object(voice_loop.wake,"status",return_value={"service":"inactive","microphone":"off"}),patch.object(voice_loop.wake_worker,"eligible_source",return_value=(None,"session locked")):
            with self.assertRaises(ValueError):voice_loop.capture(listener)
        listener.listen.assert_not_called()
        with patch.object(voice_loop.wake,"status",return_value={"service":"active","microphone":"listening"}),patch.object(voice_loop.time,"monotonic",side_effect=[0.,9.]):
            with self.assertRaises(ValueError):voice_loop.capture(listener)
        listener.listen.assert_not_called()
    def test_voice_reply_cancellation_not_saved(self):
        from luna_core import conversation
        cancel=Cancellation()
        class Backend:
            def stream(self,settings,prompt,history,metrics,**kw):
                yield "partial"
                cancel.cancel()
                metrics["done_reason"]="stop"
        with tempfile.TemporaryDirectory() as tmp:
            db=Memory(Path(tmp)/"memory.sqlite3")
            session=conversation.Conversation(db,Backend(),"qwen3:1.7b",remember=True)
            with self.assertRaises(Cancelled):session.reply("hello",cancel=cancel)
            self.assertEqual(db.sessions(),[]);self.assertEqual(session.history,[])
    def test_voice_conversation_recovers_from_failed_turn(self):
        from luna_core import conversation
        from unittest.mock import Mock
        session=Mock();session.reply.side_effect=BackendError("fixture backend down")
        commands=iter(("","s","q"));notices=[]
        with patch.object(conversation.stt,"Listener") as listener,patch.object(conversation.voice,"Speech") as speaker:
            listener.return_value.listen.return_value="hello"
            conversation.interactive(session,read=lambda _:next(commands),emit=lambda _:None,notice=notices.append)
            session.reply.assert_called_once()
            speaker.assert_not_called()
        self.assertTrue(any("Reply failed:" in n for n in notices))
    def test_voice_conversation_review_and_memory(self):
        from luna_core import conversation
        from unittest.mock import Mock
        for choice,expected in (("",("retry",None)),("s",("send","hello")),("q",("quit",None))):
            self.assertEqual(conversation.reviewed_prompt("hello",lambda _:choice,lambda _:None),expected)
        answers=iter(("e","corrected"))
        self.assertEqual(conversation.reviewed_prompt("hello",lambda _:next(answers),lambda _:None),("send","corrected"))
        class Backend:
            reason="stop"
            def stream(self,settings,prompt,history,metrics,recalled):
                self.history=list(history);metrics["done_reason"]=self.reason;yield "ready"
        with tempfile.TemporaryDirectory() as tmp:
            db=Memory(Path(tmp)/"memory.sqlite3");backend=Backend()
            session=conversation.Conversation(db,backend,"qwen3:1.7b")
            self.assertTrue(session.reply("hello")["complete"])
            session.reply("follow up")
            self.assertEqual(len(backend.history),2)
            self.assertEqual(db.sessions(),[])
            saved=conversation.Conversation(db,backend,"qwen3:1.7b",remember=True)
            result=saved.reply("hello")
            self.assertEqual(len(db.history(result["session"])),2)
            backend.reason="length"
            self.assertFalse(saved.reply("more")["speakable"])
            self.assertEqual(len(db.history(result["session"])),2)
            with self.assertRaises(ValueError):saved.reply("password=fixture")
        self.assertEqual(parser().parse_args(["talk","--seconds","7","--remember"]).seconds,7)
    def test_neural_voice_selection(self):
        from luna_core import voice
        import wave
        from unittest.mock import Mock
        with patch.object(voice,"neural_available",return_value=False):
            self.assertEqual(voice.choose_voice("auto"),"en-us+f3")
            with self.assertRaises(ValueError):voice.Speech().synthesize("hello","piper-amy")
        with patch.object(voice,"neural_available",return_value=True):
            self.assertEqual(voice.choose_voice("auto"),"piper-amy")
            self.assertEqual(voice.choose_voice("en-gb+f3"),"en-gb+f3")
            out=io.BytesIO()
            with wave.open(out,"wb") as wav:
                wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(22050);wav.writeframes(b"\x00\x00"*100)
            speaker=voice.Speech();speaker.run=Mock(return_value=out.getvalue())
            audio,selected=speaker.synthesize("hello")
            self.assertEqual(selected,"piper-amy")
            self.assertIn("tts_worker.py",speaker.run.call_args.args[0][2])
            self.assertEqual(speaker.run.call_args.args[1],b"hello")
            self.assertEqual(audio,out.getvalue())
        self.assertEqual(parser().parse_args(["speak","hi","--voice","piper-amy"]).voice,"piper-amy")
    def test_offline_voice(self):
        from luna_core import voice
        self.assertEqual(voice.speech_args()[:3],["espeak-ng","-v","en-us+f3"])
        self.assertEqual(len(voice.speech_text("x"*2000)),1200)
        with self.assertRaises(ValueError):voice.speech_args("invalid")
        with self.assertRaises(ValueError):voice.speech_args(rate=999)
        with self.assertRaises(ValueError):voice.speech_text("")
        speaker=voice.Speech();speaker.cancel()
        with self.assertRaises(ValueError):speaker.run(["fixture"],b"",1)
    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            env=dict(os.environ,XDG_DATA_HOME=tmp)
            output=subprocess.check_output([str(root/"tools/luna"),"history"],env=env,text=True)
            self.assertEqual(json.loads(output),[])

if __name__=="__main__":unittest.main(verbosity=2)
