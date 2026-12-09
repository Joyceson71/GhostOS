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


        finally:app.win.destroy();app.quit()

if __name__=="__main__":main()
