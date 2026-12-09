#!/usr/bin/env python3
"""Optional GTK smoke test: run inside a desktop session, no audio or launches."""
import sys
import tempfile
import time
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"lib/ghostos"))
import gi
gi.require_version("Gtk","3.0");gi.require_version("Gdk","3.0")
from gi.repository import Gtk,Gdk,Gio,GLib
from luna_core.memory import Memory
from luna_core import workspace

class Backend:
    def models(self):return [("qwen3:1.7b",1500000000)]
    def stream(self,settings,prompt,history=(),**kw):
        assert "8421" in prompt
        kw["metrics"].update(done_reason="stop",first_text_seconds=.12,wall_seconds=.4,load_seconds=.01,tokens_per_second=25)
        yield "8421"

def wait(app):
    end=time.monotonic()+15
    while app.busy and time.monotonic()<end:
        while GLib.MainContext.default().pending():GLib.MainContext.default().iteration(False)
        time.sleep(.02)
    assert not app.busy,"UI operation timeout"
    while GLib.MainContext.default().pending():GLib.MainContext.default().iteration(False)

def main():
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp);db=Memory(base/"memory.sqlite3")
        app=workspace.make_app(Gtk,Gdk,Gio,GLib,memory=db,backend=Backend(),application_id="org.ghostos.LunaWorkspaceSmoke",wake_open=True)
        assert app.register(None)
        app.activate()
        try:
            app.win.hide();wait(app)
            assert app.stack.get_visible_child_name()=="chat"
            assert hasattr(app,"wake_off") and hasattr(app,"wake_label")
            assert hasattr(app,"reactor") and app.lookup_action("wake") is not None
            app.stack.set_visible_child_name("home");app.lookup_action("wake").activate(None)
            assert app.stack.get_visible_child_name()=="chat"
            pages=[app.stack.child_get_property(c,"name") for c in app.stack.get_children()]
            print("Pages:",pages,flush=True)
            assert set(pages)=={"home","chat","system","actions","browser","projects","activity","memory","settings"}
            assert not app.run_workflow_button.get_sensitive()
            app.action_request.set_text("Open VS Code");app.preview_request();wait(app)
            assert app.pending_plan.mutating and app.run_workflow_button.get_sensitive()
            app.action_request.set_text("Check my system")
            assert app.pending_plan is None and not app.run_workflow_button.get_sensitive()
            app.preview_request();wait(app)
            assert app.pending_plan.name=="health"
            app.run_workflow();wait(app)
            assert "Outcome: completed" in app.text(app.action_view)
            assert app.pending_plan is None
            app.action_request.set_text("Open VS Code");app.preview_request();wait(app)
            app.approval=lambda *_:False
            app.run_workflow();wait(app)
            assert "Outcome: declined" in app.text(app.action_view)
            app.check_system();wait(app)
            assert "CPU samples:" in app.text(app.system_view)
            print("Live system report, workflow and decline handling passed",flush=True)
            page=base/"page.txt";page.write_text("Port 8421")
            assert app.page_file.set_filename(str(page))
            app.read_page();wait(app)
            assert app.ask_page_button.get_sensitive()
            app.ask_page();wait(app)
            assert "8421" in app.text(app.page_answer)
            assert db.sessions()==[]
            app.stack.set_visible_child_name("chat")
            app.prompt.set_text("Reply 8421");app.send();wait(app)
            assert "8421" in app.text(app.chat)
            assert "First text: 0.12s" in app.chat_metrics.get_text()
            assert "Speed: 25.00 tok/s" in app.chat_metrics.get_text()
            assert db.sessions()==[]
            app.new_chat()
            assert "Timing appears" in app.chat_metrics.get_text()

            app.prompt.set_text("Calculate 21 * 4");app.send();wait(app)
            assert "84" in app.text(app.chat)
            assert "Local tool: calculate" in app.chat_metrics.get_text()
            app.prompt.set_text("Open VS Code");app.send();wait(app)
            assert app.stack.get_visible_child_name()=="actions"
            assert app.pending_plan.mutating
            app.approval=lambda *_:False
            app.run_workflow();wait(app)
            assert "Outcome: declined" in app.text(app.action_view)
            assert db.sessions()==[]
            app.invalidate_page();assert not app.ask_page_button.get_sensitive()
            print("Export review, mocked model answer, no memory write, stale preview invalidation passed",flush=True)
            from luna_core import consolidation
            a=consolidation.add(db,"decision","editor","VS Code")
            b=consolidation.add(db,"decision","editor","Neovim")
            app.reload_memory();app.show_consolidated();wait(app)
            assert "conflicting" in app.text(app.memory_view)
            assert "VS Code" in app.text(app.memory_view) and "Neovim" in app.text(app.memory_view)
            db.delete(b["session"]);app.reload_memory();app.show_consolidated();wait(app)
            assert "Neovim" not in app.text(app.memory_view)
            assert "consistent" in app.text(app.memory_view)
            print("Consolidated memory conflict and deletion view passed",flush=True)
            from luna_core import learning
            assert not app.use_learning.get_active()
            lesson=learning.teach(db,"correction","database","Use SQLite")
            app.show_learning();wait(app)
            assert "Use SQLite" in app.text(app.memory_view)
            assert "APPROVED LEARNING" in app.text(app.memory_view)
            learning.remove(db,lesson["id"]);app.show_learning();wait(app)
            assert "Use SQLite" not in app.text(app.memory_view)
            print("Explicit learning view and removal passed",flush=True)
            from unittest.mock import patch
            from luna_core import voice_loop,voice
            app.new_chat();app.stack.set_visible_child_name("chat");app.voice_foreground=lambda:True
            app.prompt.set_text("")
            existing_sessions=db.sessions()
            events=[]
            def capture(listener,seconds):
                events.append("capture");return "Reply 8421"
            def speak(speaker,text,name,rate):
                events.append("speak");assert text=="8421"
            def until(predicate):
                end=time.monotonic()+10
                while not predicate() and time.monotonic()<end:
                    while GLib.MainContext.default().pending():GLib.MainContext.default().iteration(False)
                    time.sleep(.02)
                assert predicate(),(app.voice_loop.state,app.status.get_text())
            with patch.object(voice_loop,"capture",side_effect=capture),patch.object(voice.Speech,"speak",speak):
                app.begin_voice_loop("qwen3:1.7b",None);wait(app)
                assert app.voice_loop.state=="review" and app.prompt.get_text()=="Reply 8421"
                assert events==["capture"] and app.chat_history==[]
                app.send();until(lambda:app.voice_loop.state=="review" and len(events)==3)
                assert events==["capture","speak","capture"]
                assert app.chat_history[-1]["content"]=="8421"
                app.stop_voice_loop();assert not app.voice_loop.active and app.prompt.get_text()==""
                assert db.sessions()==existing_sessions
                app.begin_voice_loop("qwen3:1.7b",None);wait(app)
                assert app.voice_loop.state=="review"
                app.voice_loop.deadline=time.monotonic()-1
                app.voice_loop_tick();assert not app.voice_loop.active
                assert len(events)==4
            print("Reviewed voice loop, playback handoff, explicit stop and idle expiry passed (mock audio)",flush=True)
            from luna_core import reminders
            reminder=reminders.schedule(db,"Review fixture reminder",30)
            app.stack.set_visible_child_name("home");app.show_reminders();wait(app)
            assert "Review fixture reminder" in app.text(app.home)
            assert reminder["id"] in app.text(app.home)
            reminders.cancel(db,reminder["id"]);app.show_reminders();wait(app)
            assert "cancelled" in app.text(app.home)
            reminders.remove(db,reminder["id"]);app.show_reminders();wait(app)
            assert "Review fixture reminder" not in app.text(app.home)
            print("Local reminder dashboard and management passed (no notifications sent)",flush=True)
            from luna_core import health_monitor
            app.stack.set_visible_child_name("system");app.show_health();wait(app)
            assert "LOCAL HEALTH MONITOR" in app.text(app.system_view)
            assert "fresh_snapshot" in app.text(app.system_view)
            assert not health_monitor.enabled(db)
            app.change_health(True);wait(app)
            assert health_monitor.enabled(db)
            app.change_health(False);wait(app)
            assert not health_monitor.enabled(db)
            print("Health dashboard and explicit opt-in controls passed (no notifications sent)",flush=True)
            app.stack.set_visible_child_name("home")
            app.refresh_dashboard(force=True)
            until(lambda:not app.dashboard_pending)
            assert len(app.dashboard_cards)==6
            assert app.dashboard_cards[4][1].get_text()=="Online"
            assert "REMINDERS" in app.text(app.home)
            assert "Observed" in app.dashboard_stamp.get_text()
            app.show_reminders();wait(app)
            text=app.text(app.home)
            app.refresh_dashboard();until(lambda:not app.dashboard_pending)
            assert app.text(app.home)==text
            app.refresh_dashboard(force=True);until(lambda:not app.dashboard_pending)
            assert "RECENT ACTIVITY" in app.text(app.home)
            print("Dashboard cards, refresh and detail-view preservation passed",flush=True)
            # Starting the model is explicit and must preserve the draft.
            from luna_core import service
            app.stack.set_visible_child_name("chat");app.prompt.set_text("Preserved draft")
            with patch.object(service,"ensure_backend",return_value=[("qwen3:1.7b",1500000000)]) as start:
                app.refresh_backend(start=False);wait(app);start.assert_not_called()
                app.refresh_backend(start=True);wait(app);start.assert_called_once_with(app.backend)
            assert app.prompt.get_text()=="Preserved draft"
            print("Explicit backend startup and draft preservation passed",flush=True)







        finally:app.win.destroy();app.quit()

if __name__=="__main__":main()
