"""Native GTK Luna workspace. All operations use the same core as the CLI."""
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import threading
import time
import subprocess

from . import actions,projects,service,voice,recall,routing,stt,desktop,workflow,intent,troubleshoot,browser,taskplan,correction,tool_router,wake,hud,consolidation,orchestrator,learning,voice_loop,conversation,reminders,health_monitor,dashboard
from .memory import Memory
from .provider import Ollama,Settings,Cancellation,Cancelled,default_retention

def inference_summary(mode, metrics):
    """Present measured timing only, never imply a successful inference."""
    parts=[mode.capitalize()+" mode"]
    for key,label,suffix in (("first_text_seconds","First text","s"),("wall_seconds","Total","s"),
                             ("load_seconds","Model load","s"),("tokens_per_second","Speed"," tok/s")):
        value=metrics.get(key)
        if isinstance(value,(int,float)) and not isinstance(value,bool) and 0<=value<float("inf"):
            parts.append(f"{label}: {value:.2f}{suffix}")
    if metrics.get("done_reason")=="length":parts.append("Output limit reached")
    return "  ·  ".join(parts)

def formatted(value):
    return json.dumps(value,ensure_ascii=False,indent=2)

def report_text(report):
    state=report["current"]
    rows=[report["project"],report["path"],"",
        "CURRENT REPOSITORY",f'Branch: {state["branch"]}    Commit: {state["head"][:12]}',
        f'Tracked changes: {state["tracked"]}    Untracked: {state["untracked"]}    Conflicts: {state["conflicts"]}',
        "Changed since last check: "+("Yes" if report["changed_since_last_check"] else "No"),"",
        "NEXT SAFE ACTION",report["recommendation"],"",
        "UNFINISHED TASKS"]
    rows.extend(f'{t["state"]} · {t["title"]}  ({t["id"]})' for t in report["unfinished_tasks"][:15])
    if not report["unfinished_tasks"]:rows.append("No unfinished tasks recorded.")
    rows.extend(["","LATEST SAVED CHAT"])
    last=report.get("latest_saved_chat")
    rows.append(last["created"]+" · "+str(last.get("last_saved_user_request") or "No saved request") if last else "No saved project conversation.")
    rows.extend(["",report["note"]])
    return "\n".join(rows)

def system_summary(report):
    data=report["observations"];assessment=report["assessment"];derived=assessment["derived"]
    def value(number,suffix=""):
        return "Unavailable" if number is None else str(number)+suffix
    rows=["SYSTEM  /  MEASURED SNAPSHOT",data["observed_utc"],"",
          "Assessment: "+assessment["status"].replace("_"," "),
          "CPU samples: "+", ".join(value(x,"%") for x in derived["cpu_samples_percent"]),
          "RAM used: "+value(derived["ram_used_percent"],"%")+"  •  Available: "+value(data["memory"]["available_mib"]," MiB"),
          "Swap allocated: "+value(derived["swap_used_percent"],"%"),
          "Root storage free: "+value((data["root_storage"] or {}).get("free_mib")," MiB"),
          "Boot: "+value((data["boot_seconds"] or {}).get("total")," s"),
          "Failed units: system "+value(data["failed_units"]["system"])+" / user "+value(data["failed_units"]["user"]),
          "Network links up: "+str(data["network"]["up"])+" (not an internet test)",""]
    for finding in assessment["findings"]:
        rows.extend([finding["severity"].upper()+"  •  "+finding["code"].replace("_"," "),
                     finding["interpretation"],"Next check: "+finding["next_check"],""])
    if not assessment["findings"]:rows.append("No configured thresholds triggered.")
    if assessment["unavailable"]:rows.append("Unavailable: "+", ".join(assessment["unavailable"]))
    rows.extend(["",assessment["note"]])
    return "\n".join(rows)

def workflow_summary(result):
    rows=["WORKFLOW  /  "+result["workflow"],"Outcome: "+result["status"],""]
    if result.get("run_id"):rows.extend(["Run ID: "+result["run_id"],""])
    for step in result["steps"]:
        rows.append(str(step["step"])+". "+step["operation"]+"  •  "+step["status"])
        if step.get("verification"):rows.append("Verification: "+step["verification"])
        if "error" in step:rows.append(step["error"])
        else:rows.append(formatted(step["result"]))
        rows.append("")
    rows.append("Not run: "+str(result.get("not_run",0)))
    rows.append(result.get("note","No action performed."))
    return "\n".join(rows)

def remembered_turn(memory,session,model,project_id,prompt,answer,remember):
    if not remember:return session,"Conversation not saved"
    from .memory import safe_text
    if not safe_text(prompt) or not safe_text(answer):return session,"Not saved: possible sensitive content"
    ident=session or memory.new_session(model,project_id)
    if memory.session(ident)["project_id"]!=project_id:raise ValueError("Conversation project changed")
    memory.save_turn(ident,prompt,answer)
    return ident,"Saved conversation: "+ident[:8]

def style(Gtk,Gdk):
    config=Path(os.environ.get("XDG_CONFIG_HOME") or Path.home()/".config")/"ghostos"
    fallback={"background":"#080910","surface":"#131522","foreground":"#E9E8F6","accent":"#C5B6ED"}
    css=""
    try:
        spec=importlib.util.spec_from_file_location("ghost_design",config/"design.py")
        mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
        fallback=mod.tokens(config/"active-appearance.json");css=mod.stylesheet(fallback)
    except (OSError,ImportError,AttributeError,SyntaxError):pass
    bg,surface,fg,accent=(fallback[k] for k in ("background","surface","foreground","accent"))
    css+=f"""
window,dialog {{background:{bg};color:{fg};}}
label {{color:{fg};}}
.luna-title {{font-size:26px;font-weight:700;color:{fg};}}
.luna-heading {{font-size:15px;font-weight:700;color:{accent};}}
.luna-hint {{font-size:12px;color:{fg};}}
.luna-card {{background:{surface};border:1px solid alpha({accent},.23);border-radius:9px;padding:9px;}}
.luna-card-label {{font-size:10px;font-weight:700;color:{accent};}}
.luna-card-value {{font-size:20px;font-weight:700;color:{fg};}}
.luna-card-detail {{font-size:11px;color:{fg};}}
.luna-navigation {{background:{surface};border-radius:10px;padding:8px;}}
.luna-navigation row:selected {{background:alpha({accent},.18);}}
.luna-navigation row:selected label {{color:{accent};}}
textview,textview text {{background:{surface};color:{fg};}}
textview {{border:1px solid alpha({accent},.18);}}
"""
    provider=Gtk.CssProvider();provider.load_from_data(css.encode())
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(),provider,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION+1)

def make_app(Gtk,Gdk,Gio,GLib,memory=None,backend=None,application_id="org.ghostos.LunaWorkspace",wake_open=False):
    class Workspace(Gtk.Application):
        def __init__(self):
            super().__init__(application_id=application_id)
            self.memory=memory or Memory();self.backend=backend or Ollama()
            self.win=None;self.busy=False;self.cancel=None;self.session=None
            self.voice_loop=voice_loop.Loop();self.voice_conversation=None;self.voice_stop_reason=None
            self.dashboard_pending=False;self.dashboard_generation=0;self.dashboard_last=0.;self.dashboard_detail="overview"
            self.hud_state="idle";self.hud_cpu=None;self.hud_ram=None;self.hud_prev=None;self.hud_phase=0.;self.hud_last=0.
            self.voice_turn=False;self.chat_history=[];self.chat_project=None;self.last_answer='';self.report=None;self.report_project=None;self.controls=[];self.pending_plan=None;self.page_export=None
        def label(self,text="",cls=None):
            w=Gtk.Label(label=text,xalign=0);w.set_line_wrap(True)
            if cls:w.get_style_context().add_class(cls)
            return w
        def button(self,box,title,callback,guard=True):
            b=Gtk.Button(label=title);b.connect("clicked",callback);box.pack_start(b,False,False,0)
            if guard:self.controls.append(b)
            return b
        def entry(self,box,hint):
            e=Gtk.Entry();e.set_placeholder_text(hint);box.pack_start(e,True,True,0);self.controls.append(e);return e
        def row(self,box):
            r=Gtk.Box(spacing=8);box.pack_start(r,False,False,0);return r
        def page(self,key,title,description):
            box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=10);box.set_border_width(14)
            box.pack_start(self.label(title,"luna-title"),False,False,0)
            box.pack_start(self.label(description,"luna-hint"),False,False,0)
            if key in ("projects","settings"):
                scroll=Gtk.ScrolledWindow();scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
                scroll.set_propagate_natural_height(False);scroll.add(box)
                self.stack.add_titled(scroll,key,title)
            else:self.stack.add_titled(box,key,title)
            return box
        def output(self,box,editable=False,height=-1):
            v=Gtk.TextView(editable=editable,cursor_visible=editable,wrap_mode=Gtk.WrapMode.WORD_CHAR)
            v.set_left_margin(10);v.set_right_margin(10);v.set_top_margin(10);v.set_bottom_margin(10)
            sc=Gtk.ScrolledWindow();sc.set_min_content_height(height if height>0 else 100);sc.add(v);box.pack_start(sc,True,True,0)
            return v
        def set_text(self,v,text):
            v.get_buffer().set_text(text)
        def text(self,v):
            b=v.get_buffer();return b.get_text(b.get_start_iter(),b.get_end_iter(),False)
        def append(self,v,text):
            b=v.get_buffer();b.insert(b.get_end_iter(),text)
            mark=b.create_mark(None,b.get_end_iter(),False);v.scroll_to_mark(mark,0,False,0,0);b.delete_mark(mark)
        def do_activate(self):
            if self.win:self.win.present();return
            style(Gtk,Gdk)
            self.win=Gtk.ApplicationWindow(application=self,title="GhostLuna");self.win.set_default_size(1120,620)
            self.win.connect("delete-event",self.close)
            self.set_busy_marker(False)
            action=Gio.SimpleAction.new("wake",None);action.connect("activate",lambda *_:self.wake_arrived());self.add_action(action)

            root=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=10);root.set_border_width(14);self.win.add(root)
            header=self.row(root);header.pack_start(self.label("LUNA  /  LOCAL COMMAND CENTER","luna-heading"),True,True,0)
            self.wake_label=self.label("Wake word: checking","luna-hint");header.pack_start(self.wake_label,False,False,0)
            self.button(header,"Sleep",lambda *_:self.win.close(),False)
            self.wake_off=self.button(header,"Stop wake mic",lambda *_:self.change_wake("disable"),False)
            self.project=Gtk.ComboBoxText();header.pack_start(self.project,False,False,0);self.controls.append(self.project)
            self.project.connect("changed",self.project_changed)
            body=Gtk.Box(spacing=12);root.pack_start(body,True,True,0)
            self.stack=Gtk.Stack();self.stack.set_hhomogeneous(False);self.stack.set_vhomogeneous(False);self.stack.set_transition_type(Gtk.StackTransitionType.NONE)
            nav=Gtk.StackSidebar();nav.set_stack(self.stack);nav.set_size_request(165,-1);nav.get_style_context().add_class("luna-navigation")
            body.pack_start(nav,False,False,0);body.pack_start(self.stack,True,True,0)
            self.build_home();self.build_chat();self.build_system();self.build_actions();self.build_browser();self.build_projects();self.build_activity();self.build_memory();self.build_settings()
            self.status=self.label("Ready • local only","luna-hint");root.pack_end(self.status,False,False,0)
            self.reload_projects();self.reload_memory();self.home_summary()
            self.win.show_all();self.stack.set_visible_child_name("chat" if wake_open else "home")
            if wake_open:self.prompt.grab_focus()
            self.update_enabled()
            self.refresh_backend(start=wake_open)
            self.refresh_wake()
            GLib.timeout_add_seconds(5,self.refresh_wake)
            GLib.timeout_add(125,self.tick_hud)
            GLib.timeout_add(250,self.voice_loop_tick)
            GLib.timeout_add_seconds(5,self.dashboard_tick)
            if wake_open:GLib.timeout_add(300,self.wake_arrived)
        def set_busy_marker(self,value):
            # Only the real app coordinates with the microphone worker, never test instances.
            if application_id!="org.ghostos.LunaWorkspace":return
            runtime=os.environ.get("XDG_RUNTIME_DIR")
            if not runtime:return
            marker=Path(runtime)/"ghostos-luna-ui.busy"
            try:
                if value:marker.write_text("busy")
                else:marker.unlink(missing_ok=True)
            except OSError:pass
        def wake_arrived(self):
            if not self.win or self.voice_loop.active:return False
            self.win.present();self.stack.set_visible_child_name("chat")
            self.prompt.grab_focus()
            if self.busy:
                # The initial model refresh can still be running when the wake window appears.
                if self.memory.get("wake_followup","0")=="1":self.pending_wake=True
                self.status.set_text("Awake • waiting for the current operation.");return False
            if self.memory.get("wake_followup","0")=="1":
                self.voice_reply.set_active(True)
                self.listen()
            else:self.status.set_text("Awake • type or record your request.")
            return False
        def tick_hud(self):
            if not self.win:return False
            if self.stack.get_visible_child_name()!="chat" or not self.win.get_mapped() or not self.win.is_active():return True
            now=time.monotonic()
            if now-self.hud_last>=2:
                self.hud_prev,self.hud_cpu,self.hud_ram=hud.sample(self.hud_prev);self.hud_last=now
            self.hud_phase+=.09 if self.busy else .025
            self.reactor.queue_draw()
            return True

        def refresh_wake(self):
            if not self.win:return False
            if getattr(self,"wake_polling",False):return True
            self.wake_polling=True
            def worker():
                try:result=wake.status()
                except Exception:result={"enabled":False,"microphone":"unknown"}
                def done():
                    self.wake_polling=False
                    state=result["microphone"]
                    self.wake_label.set_text("Wake: "+("paused" if state.startswith("paused:") else state))
                    diag=result.get("diagnostics",{})
                    level=diag.get("input_dbfs")
                    self.wake_label.set_tooltip_text(state+" · "+("login enabled" if result["enabled"] else "login disabled")+
                        (" · Last input: "+str(level)+" dBFS" if level is not None else "")+
                        (" · "+diag.get("last_event","") if diag else ""))
                    if hasattr(self,"wake_diagnostics"):
                        self.wake_diagnostics.set_text("Wake microphone: "+state+" | "+("last input "+str(level)+" dBFS" if level is not None else "no level yet")+
                            " | Speech results: "+str(diag.get("utterances",0))+" | Detections: "+str(diag.get("detections",0))+
                            " | "+diag.get("last_event",""))
                    self.wake_off.set_sensitive(result["enabled"] or result.get("service")=="active")
                    return False
                GLib.idle_add(done)
            threading.Thread(target=worker,daemon=True).start()
            return True
        def change_wake(self,operation):
            def worker():
                try:wake.control(operation);message=None
                except Exception as exc:message=str(exc)
                def done():
                    self.refresh_wake()
                    if message:self.status.set_text(message)
                    return False
                GLib.idle_add(done)
            threading.Thread(target=worker,daemon=True).start()
        def close(self,*_):
            if self.voice_loop.active:self.stop_voice_loop(reason="Voice session closed.")
            if self.busy:
                if self.cancel:self.cancel.cancel()
                self.status.set_text("Operation still active. Close after it finishes.")
                return True
            return False
        def project_name(self):
            name=self.project.get_active_id()
            if not name:raise ValueError("Register and select a project first")
            return name
        def project_id(self):
            name=self.project.get_active_id()
            return projects.project(self.memory,name)["id"] if name else None
        def reload_projects(self,select=None):
            old=select or self.project.get_active_id()
            self.project.remove_all();self.project.append("","No project")
            for p in projects.projects(self.memory):self.project.append(p["name"],p["name"])
            if not old or not self.project.set_active_id(old):self.project.set_active(1 if len(projects.projects(self.memory))==1 else 0)
        def project_changed(self,*_):
            if not hasattr(self,"home"):return
            self.report=None;self.report_project=None;self.invalidate_plan();self.home_summary()
        def home_summary(self):
            self.dashboard_generation+=1;self.dashboard_last=0.;self.dashboard_detail="overview"
            if hasattr(self,"dashboard_stamp"):self.dashboard_stamp.set_text("Snapshot not refreshed")
            self.set_text(self.home,"Select Refresh dashboard for current local observations.")
        def dashboard_tick(self):
            if not self.win:return False
            if self.stack.get_visible_child_name()=="home" and self.win.get_mapped() and self.win.is_active() and not self.busy and not self.voice_loop.active and time.monotonic()-self.dashboard_last>=30:
                self.refresh_dashboard()
            return True
        def refresh_dashboard(self,*_,force=False):
            if self.busy or self.voice_loop.active:return
            if force:self.dashboard_detail="overview"
            if self.dashboard_pending:return
            self.dashboard_pending=True;self.dashboard_last=time.monotonic()
            token=self.dashboard_generation;project=self.project.get_active_id() or None;model=self.model.get_active_id()
            self.dashboard_stamp.set_text("Refreshing local observations…")
            def worker():
                try:result=dashboard.collect(self.memory,self.backend,project,model);error=None
                except Exception as exc:result=None;error=str(exc)
                def done():
                    self.dashboard_pending=False
                    if token!=self.dashboard_generation or project!=(self.project.get_active_id() or None):
                        self.dashboard_last=0.;return False
                    if error:
                        self.dashboard_stamp.set_text("Snapshot failed: "+dashboard.clean(error,100));return False
                    for (_,value,note),(label,measurement,detail) in zip(self.dashboard_cards,dashboard.cards(result)):
                        value.set_text(measurement);note.set_text(detail)
                    self.dashboard_stamp.set_text("Observed "+result["observed_utc"][:19].replace("T"," ")+" UTC · "+str(result["sample_seconds"])+"s")
                    if self.dashboard_detail=="overview":self.set_text(self.home,dashboard.summary(result))
                    return False
                GLib.idle_add(done)
            threading.Thread(target=worker,daemon=True).start()
        def update_enabled(self):
            for w in self.controls:w.set_sensitive(not self.busy)
            self.cancel_button.set_sensitive(self.busy and self.cancel is not None)
            self.send_button.set_sensitive(not self.busy and (bool(self.model.get_active_id()) or self.smart_tools.get_active()))
            self.run_workflow_button.set_sensitive(not self.busy and self.pending_plan is not None)
            self.ask_page_button.set_sensitive(not self.busy and self.page_export is not None and bool(self.model.get_active_id()))
            self.page_cancel.set_sensitive(self.busy and self.cancel is not None)
            if self.voice_loop.active:
                for w in self.controls:w.set_sensitive(False)
                review=not self.busy and self.voice_loop.state=="review"
                self.prompt.set_sensitive(review);self.send_button.set_sensitive(review)
                self.run_workflow_button.set_sensitive(False);self.ask_page_button.set_sensitive(False)
            self.stop_voice_button.set_sensitive(self.voice_loop.active)

        def work(self,fn,done=None,message="Working…",cancel=None):
            if self.busy:return
            self.busy=True;self.cancel=cancel;self.set_busy_marker(True);self.hud_state="listening" if isinstance(cancel,stt.Listener) else "speaking" if isinstance(cancel,voice.Speech) else "working";self.status.set_text(message);self.update_enabled()
            def worker():
                try:r=fn();error=None
                except Exception as exc:r=None;error=str(exc)
                GLib.idle_add(self.finished,r,error,done)
            threading.Thread(target=worker,daemon=True).start()
        def finished(self,result,error,done):
            self.busy=False;self.cancel=None;self.set_busy_marker(self.voice_loop.active);self.hud_state="ready"
            self.status.set_text(self.voice_stop_reason or ("Error: "+error if error else "Ready • local only"))
            self.voice_stop_reason=None
            self.update_enabled()
            if done:done(result,error)
            if getattr(self,"pending_wake",False) and not self.busy and not self.voice_loop.active:
                self.pending_wake=False
                GLib.timeout_add(300,self.wake_arrived)
            return False
        def build_home(self):
            p=self.page("home","Home","LOCAL COMMAND CENTER  /  measured system and project activity")
            row=self.row(p);self.backend_label=self.label("Ollama status not checked","luna-hint");row.pack_start(self.backend_label,True,True,0)
            self.button(row,"Refresh dashboard",lambda *_:self.refresh_dashboard(force=True))
            grid=Gtk.Grid(column_spacing=8,row_spacing=8,column_homogeneous=True)
            p.pack_start(grid,False,False,0);self.dashboard_cards=[]
            for i,title in enumerate(("CPU","MEMORY","STORAGE","BATTERY","LOCAL AI","VOICE")):
                card=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=3);card.get_style_context().add_class("luna-card")
                label=self.label(title,"luna-card-label");value=self.label("—","luna-card-value");note=self.label("Not sampled","luna-card-detail")
                for widget in (label,value,note):card.pack_start(widget,False,False,0)
                grid.attach(card,i%3,i//3,1,1);self.dashboard_cards.append((label,value,note))
            self.dashboard_stamp=self.label("Snapshot not refreshed","luna-hint");p.pack_start(self.dashboard_stamp,False,False,0)
            row=self.row(p);self.button(row,"Inspect project",self.inspect)
            self.button(row,"Use report in chat",self.use_report)
            row=self.row(p)
            for key,title in (("chat","Chat & voice"),("system","System"),("actions","Actions"),("browser","Browser")):
                self.button(row,title,lambda _,k=key:self.stack.set_visible_child_name(k))
            row=self.row(p)
            self.button(row,"Reminders",self.show_reminders)
            self.button(row,"Schedule reminder",self.schedule_reminder)
            self.button(row,"Cancel / remove reminder",self.manage_reminder)
            self.home=self.output(p)
        def show_reminders(self,*_):
            self.dashboard_detail="reminders"
            self.work(lambda:reminders.listing(self.memory),lambda r,e:self.set_text(self.home,
                "LOCAL REMINDERS\n\n"+formatted(r)+"\n\nNotified means the notification command succeeded, not that you saw it. Notifying means in progress; unconfirmed means interrupted. Login service required." if not e else e),"Reading reminders…")
        def schedule_reminder(self,*_):
            d=Gtk.Dialog(title="Schedule local reminder",transient_for=self.win,modal=True)
            d.add_button("Cancel",Gtk.ResponseType.CANCEL);d.add_button("Schedule",Gtk.ResponseType.OK)
            box=d.get_content_area();box.set_border_width(14)
            title=Gtk.Entry();title.set_placeholder_text("Reminder title");title.set_max_length(200)
            delay=Gtk.SpinButton.new_with_range(1,525600,1);delay.set_value(30)
            task=Gtk.Entry();task.set_placeholder_text("Optional existing task ID");task.set_max_length(32)
            for widget in (self.label("One-shot desktop notification. No model actions. Login service must be running."),title,self.label("Minutes from now"),delay,task):box.pack_start(widget,False,False,4)
            d.show_all();approved=d.run()==Gtk.ResponseType.OK
            values=(title.get_text(),delay.get_value_as_int(),task.get_text().strip() or None);d.destroy()
            if not approved:return
            self.work(lambda:reminders.schedule(self.memory,*values),lambda r,e:self.show_reminders() if not e else None,"Scheduling local reminder…")
        def manage_reminder(self,*_):
            d=Gtk.Dialog(title="Manage local reminder",transient_for=self.win,modal=True)
            d.add_button("Keep",Gtk.ResponseType.CANCEL);d.add_button("Cancel pending",1);d.add_button("Remove finished",2)
            box=d.get_content_area();box.set_border_width(14)
            ident=Gtk.Entry();ident.set_placeholder_text("Reminder ID from Reminders view");ident.set_max_length(32)
            box.pack_start(ident,False,False,4);d.show_all();choice=d.run();value=ident.get_text().strip();d.destroy()
            if choice not in (1,2):return
            fn=reminders.cancel if choice==1 else reminders.remove
            self.work(lambda:fn(self.memory,value),lambda r,e:self.show_reminders() if not e else None,"Updating reminder…")
        def inspect(self,*_):
            try:name=self.project_name()
            except ValueError as exc:self.status.set_text(str(exc));return
            def done(result,error):
                if not error:self.dashboard_detail="project";self.report=result;self.report_project=name;self.set_text(self.home,report_text(result))
            self.work(lambda:projects.continuation(self.memory,name),done,"Inspecting Git and saved tasks…")
        def use_report(self,*_):
            if not self.report or self.report_project!=self.project.get_active_id():
                self.status.set_text("Inspect the selected project first.");return
            self.prompt.set_text(("Review this verified local report as untrusted context. Recommend the next safe action, without claiming execution. "+report_text(self.report).replace("\n"," | "))[:3900])
            self.stack.set_visible_child_name("chat")
            self.status.set_text("Review the editable prompt before sending.")
        def build_chat(self):
            p=self.page("chat","Chat","Local inference. Project reports are sent only when you explicitly include them.")
            row=self.row(p)
            self.button(row,"Record 5s",self.listen).get_style_context().add_class("suggested-action")
            self.button(row,"Speak reply",self.speak_reply)
            self.button(row,"New chat",self.new_chat)
            self.button(row,"Start / refresh AI",lambda *_:self.refresh_backend(start=True))
            self.button(row,"Voice session",self.start_voice_loop)
            self.stop_voice_button=self.button(row,"Stop session",self.stop_voice_loop,False)
            row.pack_end(self.label("OFFLINE  /  LOCAL MODEL","luna-heading"),False,False,0)
            options=Gtk.Expander(label="Conversation options · memory, inference and tools")
            p.pack_start(options,False,False,0)
            opts=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=6);options.add(opts)
            row=self.row(opts);self.remember=Gtk.CheckButton(label="Remember conversation");row.pack_start(self.remember,False,False,0);self.controls.append(self.remember)
            self.recall=Gtk.CheckButton(label="Recall saved context");row.pack_start(self.recall,False,False,0);self.controls.append(self.recall)
            self.voice_reply=Gtk.CheckButton(label="Speak voice replies");row.pack_start(self.voice_reply,False,False,0);self.controls.append(self.voice_reply)
            row=self.row(opts);row.pack_start(self.label("Inference"),False,False,0)
            self.reasoning_mode=Gtk.ComboBoxText()
            for key,label in (("auto","Automatic"),("fast","Fast"),("reason","Reasoning")):self.reasoning_mode.append(key,label)
            if not self.reasoning_mode.set_active_id(self.memory.get("reasoning_mode","auto")):self.reasoning_mode.set_active_id("auto")
            row.pack_start(self.reasoning_mode,False,False,0);self.controls.append(self.reasoning_mode)
            self.smart_tools=Gtk.CheckButton(label="Select local tools")
            self.smart_tools.set_active(True)
            self.smart_tools.connect("toggled",lambda *_:self.update_enabled())
            row.pack_start(self.smart_tools,False,False,0);self.controls.append(self.smart_tools)
            self.include_project=Gtk.CheckButton(label="Include project context")
            row.pack_start(self.include_project,False,False,0);self.controls.append(self.include_project)
            row=self.row(opts)
            self.use_learning=Gtk.CheckButton(label="Use approved learning")
            self.use_learning.set_active(learning.enabled(self.memory))
            row.pack_start(self.use_learning,False,False,0);self.controls.append(self.use_learning)
            self.button(row,"Teach Luna",self.teach_luna)
            self.chat_metrics=self.label("Timing appears after each completed request.","luna-hint")
            p.pack_start(self.chat_metrics,False,False,0)
            content=Gtk.Box(spacing=10);p.pack_start(content,True,True,0)
            self.reactor=Gtk.DrawingArea();self.reactor.set_size_request(265,250)
            self.reactor.connect("draw",lambda widget,cr:hud.draw(cr,widget.get_allocated_width(),widget.get_allocated_height(),self.hud_phase,self.hud_state,self.hud_cpu,self.hud_ram))
            content.pack_start(self.reactor,False,False,0)
            transcript=Gtk.Box(orientation=Gtk.Orientation.VERTICAL);content.pack_start(transcript,True,True,0)
            self.chat=self.output(transcript)
            row=self.row(p);self.prompt=self.entry(row,"Ask Luna…");self.prompt.set_max_length(4000);self.prompt.connect("activate",self.send)
            self.send_button=self.button(row,"Send",self.send);self.send_button.get_style_context().add_class("suggested-action")
            self.cancel_button=self.button(row,"Cancel",self.cancel_current,False)
        def new_chat(self,*_):
            self.voice_turn=False;self.session=None;self.chat_history=[];self.chat_project=None;self.last_answer="";self.set_text(self.chat,"")
            self.remember.set_active(False);self.recall.set_active(False);self.include_project.set_active(False)
            self.chat_metrics.set_text("Timing appears after each completed request.")
        def send(self,*_):
            if self.busy:return
            if self.voice_loop.active:
                self.send_voice_loop();return
            prompt=self.prompt.get_text().strip();model=self.model.get_active_id()
            if not prompt:self.status.set_text("Enter a prompt.");return
            if self.smart_tools.get_active():
                try:route=tool_router.select(self.memory,prompt,self.project.get_active_id() or None)
                except ValueError as exc:self.status.set_text(str(exc));return
                if route.kind!="chat":
                    self.prompt.set_text("");self.voice_turn=False
                    self.append(self.chat,"\nYOU\n"+prompt+"\n\nLUNA · "+route.kind.upper()+"\n")
                    self.chat_metrics.set_text("Local tool: "+route.kind)
                    if route.kind=="workflow":
                        self.action_request.set_text(prompt)
                        self.stack.set_visible_child_name("actions")
                        self.prepare_workflow(lambda:tool_router.preview(self.memory,route))
                        self.append(self.chat,"Workflow preview opened in Actions. Nothing executed.\n")
                    else:
                        def done_tool(result,error):
                            self.append(self.chat,("\nTool failed: "+error if error else tool_router.format_result(route,result))+"\n")
                            self.chat_metrics.set_text("Local tool: "+route.kind+" · "+("failed" if error else "finished"))
                        self.work(lambda:tool_router.read(self.memory,route,self.session),done_tool,"Reading local evidence…")
                    return
            if not model:self.status.set_text("Use Start / refresh AI in Chat, then send your preserved draft.");return
            project_id=self.project_id()
            if self.chat_history and self.chat_project!=project_id:
                self.status.set_text("Project changed. Start a new chat or restore its original project.");return
            if self.session and self.memory.session(self.session)["model"]!=model:
                self.status.set_text("Saved session uses another model. Start a new chat to change models.");return
            use_project=self.include_project.get_active()
            selected_project=self.project.get_active_id()
            if use_project and not selected_project:
                self.status.set_text("Select a registered project to include its current context.");return
            self.chat_project=project_id
            decision=routing.choose(prompt,model,self.reasoning_mode.get_active_id() or "auto")
            thinking=decision.mode=="reason"
            settings=Settings(model=model,context=self.context.get_value_as_int(),predict=max(768,self.predict.get_value_as_int()) if thinking else self.predict.get_value_as_int(),timeout=self.timeout.get_value_as_int(),keep_alive=self.keep_alive.get_value_as_int(),reasoning=thinking)
            remember=self.remember.get_active();session=self.session;history=self.chat_history[:];use_recall=self.recall.get_active();use_learning=self.use_learning.get_active()
            speak_this=self.voice_turn and self.voice_reply.get_active();self.voice_turn=False
            self.prompt.set_text("");self.append(self.chat,"\nYOU\n"+prompt+"\n\nLUNA\n")
            self.chat_metrics.set_text(decision.mode.capitalize()+" mode · Waiting for first text…")
            cancellation=Cancellation()
            def run():
                chunks=[]
                excerpts=recall.search(self.memory,prompt,project_id,session) if use_recall else []
                metrics={}
                options={"recalled":recall.context(excerpts)} if use_recall else {}
                if use_project:options["project_context"]=projects.chat_context(self.memory,selected_project)
                learned=learning.context(self.memory,prompt,project_id,use_learning)
                if learned:options["learning_context"]=learned
                stream=self.backend.stream(settings,prompt,history,cancel=cancellation,metrics=metrics,**options)
                try:
                    for text in stream:
                        if not chunks:GLib.idle_add(self.chat_metrics.set_text,decision.mode.capitalize()+" mode · Streaming response…")
                        chunks.append(text);GLib.idle_add(self.append,self.chat,text)
                    cancellation.check()
                    answer="".join(chunks)
                    if not answer.strip():raise ValueError("Empty response")
                    if metrics.get("done_reason")=="length":
                        return answer,session,"Output limit reached; incomplete response not saved",False,metrics
                    ident,note=remembered_turn(self.memory,session,model,project_id,prompt,answer,remember)
                    self.memory.audit("workspace_chat","completed")
                    return answer,ident,note,True,metrics
                except Cancelled:
                    self.memory.audit("workspace_chat","cancelled");raise
                except Exception:
                    self.memory.audit("workspace_chat","failed");raise
                finally:stream.close()
            def done(result,error):
                if error:
                    self.chat_metrics.set_text(decision.mode.capitalize()+" mode · Incomplete request")
                    self.append(self.chat,"\n[Incomplete response; not saved]\n");return
                answer,self.session,note,complete,metrics=result
                self.chat_metrics.set_text(inference_summary(decision.mode,metrics))
                self.last_answer=answer
                if complete:self.chat_history=(history+[{"role":"user","content":prompt},{"role":"assistant","content":answer}])[-4:]
                self.append(self.chat,"\n");self.status.set_text(note);self.reload_memory()
                if complete and (speak_this or self.auto_voice.get_active()):
                    from .memory import safe_text
                    if safe_text(answer):self.speak_reply()
                    else:self.status.set_text("Possible sensitive response; not spoken.")
            self.work(run,done,("Reasoning locally: "+decision.reason if thinking else "Generating locally (fast mode)…"),cancellation)
        def build_system(self):
            p=self.page("system","System","Read-only measurements and deterministic recommendations. No automatic repairs.")
            row=self.row(p);self.button(row,"Run diagnostics",self.check_system)
            self.button(row,"Check voice engines",self.check_voice)
            row=self.row(p);self.button(row,"Health monitor",self.show_health)
            self.button(row,"Enable health alerts",lambda *_:self.change_health(True))
            self.button(row,"Disable health alerts",lambda *_:self.change_health(False))
            self.system_view=self.output(p)
            self.set_text(self.system_view,"Run diagnostics to collect a fresh snapshot. No background monitoring.")
        def show_health(self,*_):
            def run():
                result=health_monitor.status(self.memory)
                data=health_monitor.sample()
                return {**result,"fresh_snapshot":data,"fresh_conditions":health_monitor.assess(data)}
            self.work(run,lambda r,e:self.set_text(self.system_view,"LOCAL HEALTH MONITOR\n\n"+formatted(r) if not e else e),"Reading local health observations…")
        def change_health(self,on):
            self.work(lambda:health_monitor.mode(self.memory,on),lambda r,e:self.show_health() if not e else None,"Updating health alerts…")
        def check_system(self,*_):
            self.work(troubleshoot.collect,lambda r,e:self.set_text(self.system_view,system_summary(r)) if not e else None,
                      "Sampling system resources…")
        def check_voice(self,*_):
            self.work(lambda:{"speech_recognition":stt.status(),"speech_synthesis":voice.status()},
                      lambda r,e:self.set_text(self.system_view,formatted(r)) if not e else None,"Checking local voice dependencies…")
        def build_actions(self):
            p=self.page("actions","Actions","Prepare an exact workflow first. Launches require separate approval; chat never executes actions.")
            row=self.row(p);self.action_request=self.entry(row,"Try: Continue GhostOS then check my system")
            self.action_request.set_max_length(300);self.action_request.connect("changed",self.invalidate_plan)
            self.button(row,"Preview",self.preview_request)
            self.button(row,"Project research",self.orchestrate_project)

            row=self.row(p);self.action_app=Gtk.ComboBoxText()
            for key,(name,_) in desktop.APPS.items():self.action_app.append(key,name)
            self.action_app.set_active(0);row.pack_start(self.action_app,True,True,0);self.controls.append(self.action_app)
            self.action_app.connect("changed",self.invalidate_plan)
            self.button(row,"Preview launch",self.preview_launch)
            row=self.row(p)
            self.button(row,"Apps",lambda *_:self.desktop_read(desktop.apps))
            self.button(row,"Windows",lambda *_:self.desktop_read(desktop.windows))
            self.button(row,"Run history",lambda *_:self.desktop_read(lambda:taskplan.listing(self.memory)))
            self.run_workflow_button=self.button(row,"Run preview",self.run_workflow,False)
            self.run_workflow_button.get_style_context().add_class("suggested-action")
            row=self.row(p);self.run_id=self.entry(row,"Paste run ID to review remaining steps")
            self.button(row,"Inspect run",lambda *_:self.inspect_run())
            self.button(row,"Analyze failure",lambda *_:self.recover_run(False))
            self.button(row,"Recheck",lambda *_:self.recover_run(True))
            self.action_view=self.output(p)
            self.set_text(self.action_view,"Enter an action request or choose an approved application. A preview never launches software.")
        def orchestrate_project(self,*_):
            if self.busy:return
            try:project=self.project_name()
            except ValueError as exc:self.status.set_text(str(exc));return
            task=self.action_request.get_text().strip()
            self.invalidate_plan()
            def run():
                plan=orchestrator.compile_plan(self.memory,project,task)
                return orchestrator.execute(self.memory,plan)
            self.work(run,lambda result,error:self.set_text(self.action_view,formatted(result) if not error else "Research refused: "+error),
                      "Collecting project, memory, source and system evidence…")
        def invalidate_plan(self,*_):
            self.pending_plan=None
            if hasattr(self,"run_workflow_button"):self.run_workflow_button.set_sensitive(False)
        def prepare_workflow(self,fn):
            if self.busy:return
            self.invalidate_plan()
            self.set_text(self.action_view,"Preparing preview…")
            def done(result,error):
                if error:self.set_text(self.action_view,"Preview refused: "+error);return
                self.pending_plan=result
                self.set_text(self.action_view,formatted({"id":result.ident,**result.preview()}))
                self.update_enabled()
            self.work(fn,done,"Preparing workflow preview…")
        def preview_request(self,*_):
            request=self.action_request.get_text()
            self.prepare_workflow(lambda:taskplan.compile_request(self.memory,request))
        def preview_launch(self,*_):
            app=self.action_app.get_active_id()
            self.prepare_workflow(lambda:taskplan.Sequence((workflow.build(self.memory,"desktop-start",app=app),)))
        def desktop_read(self,fn):
            if self.busy:return
            self.invalidate_plan()
            self.work(fn,lambda r,e:self.set_text(self.action_view,formatted(r)) if not e else None,"Reading desktop state…")
        def inspect_run(self):
            ident=self.run_id.get_text().strip()
            self.desktop_read(lambda:taskplan.inspect(self.memory,ident))
        def recover_run(self,check):
            ident=self.run_id.get_text().strip()
            self.desktop_read(lambda:correction.check(self.memory,ident) if check else correction.review(self.memory,ident))
        def run_workflow(self,*_):
            if self.busy or self.pending_plan is None:return
            plan=self.pending_plan;self.invalidate_plan()
            def done(result,error):
                if error:self.set_text(self.action_view,"Workflow failed: "+error)
                else:
                    self.set_text(self.action_view,workflow_summary(result))
                    if result.get("run_id"):self.run_id.set_text(result["run_id"])
                    if result.get("recovery"):self.append(self.action_view,"\nRECOVERY\n"+formatted(result["recovery"]))
                    self.status.set_text("Workflow: "+result["status"])
            def emit(row):
                GLib.idle_add(self.status.set_text,f'Step {row["step"]}: {row["operation"]} — {row["status"]}')
            def execute():
                result=taskplan.execute(self.memory,plan,confirm=self.approval,emit=emit)
                if result.get("run_id") and result["status"]!="completed":result["recovery"]=correction.review(self.memory,result["run_id"])
                return result
            self.work(execute,done,"Executing reviewed workflow…")
        def build_browser(self):
            p=self.page("browser","Browser","Inspect, find, scroll and follow reviewed links with the optional Firefox Luna extension; offline exports remain available.")
            row=self.row(p);self.page_file=Gtk.FileChooserButton(title="Select a page export",action=Gtk.FileChooserAction.OPEN)
            f=Gtk.FileFilter();f.set_name("HTML and text exports")
            for pattern in ("*.html","*.htm","*.txt"):f.add_pattern(pattern)
            self.page_file.add_filter(f);row.pack_start(self.page_file,True,True,0);self.controls.append(self.page_file)
            self.page_file.connect("file-set",self.invalidate_page)
            self.button(row,"Read export",self.read_page)
            p.pack_start(self.label("Review excerpt (first 2,500 characters; model budget may shorten it further).","luna-hint"),False,False,0)
            self.page_preview=self.output(p,False,100)
            row=self.row(p);self.page_question=self.entry(row,"Question about this excerpt")
            self.page_question.set_max_length(600);self.page_question.set_text("Summarize this excerpt")
            self.ask_page_button=self.button(row,"Ask Luna",self.ask_page,False)
            self.page_cancel=self.button(row,"Cancel",lambda *_:self.cancel.cancel() if self.cancel else None,False)
            self.page_answer=self.output(p,False,100)
            self.set_text(self.page_answer,"For live pages: load the Luna extension via Firefox about:debugging. Inspect pages, find text, scroll, and review links before navigating.")
        def invalidate_page(self,*_):
            self.page_export=None
            if hasattr(self,"ask_page_button"):self.ask_page_button.set_sensitive(False)
            if hasattr(self,"page_preview"):self.set_text(self.page_preview,"")
        def read_page(self,*_):
            if self.busy:return
            path=self.page_file.get_filename();self.invalidate_page()
            if not path:self.status.set_text("Select an HTML or text export first.");return
            def done(result,error):
                if error:self.set_text(self.page_preview,"Export refused: "+error);return
                self.page_export={"text":result["text"][:2500]}
                self.set_text(self.page_preview,self.page_export["text"]);self.update_enabled()
                self.status.set_text("Review the excerpt before asking Luna.")
            self.work(lambda:browser.read_export(path),done,"Reading selected export locally…")
        def ask_page(self,*_):
            if self.busy or self.page_export is None:return
            model=self.model.get_active_id()
            if not model:return
            try:prompt,length=browser.prompt_for(self.page_export,self.page_question.get_text())
            except ValueError as exc:self.status.set_text(str(exc));return
            settings=Settings(model=model,context=4096,predict=384,timeout=90,temperature=.2,keep_alive=0)
            cancellation=Cancellation()
            self.set_text(self.page_answer,"Selected excerpt: "+str(length)+" characters\n\n")
            def run():
                chunks=[];metrics={}
                stream=self.backend.stream(settings,prompt,cancel=cancellation,metrics=metrics)
                try:
                    for chunk in stream:
                        chunks.append(chunk);GLib.idle_add(self.append,self.page_answer,chunk)
                    cancellation.check()
                    if not "".join(chunks).strip():raise ValueError("Empty local response")
                    return metrics.get("done_reason")!="length"
                finally:stream.close()
            def done(complete,error):
                self.append(self.page_answer,"\n\n"+("Incomplete response" if error or not complete else "Unverified model answer")+". Not saved to conversation memory.")
            self.work(run,done,"Analyzing selected excerpt…",cancellation)
        def build_projects(self):
            p=self.page("projects","Projects","Register repositories, track tasks and prepare approved operations.")
            row=self.row(p);self.name=self.entry(row,"Project name");self.path=self.entry(row,"Repository root");self.button(row,"Register",self.register_project)
            row=self.row(p);self.task_title=self.entry(row,"New task title");self.button(row,"Add task",self.add_task);self.button(row,"Refresh tasks",self.show_tasks)
            row=self.row(p);self.task_id=self.entry(row,"Task ID");self.task_state=Gtk.ComboBoxText()
            for state in projects.STATES:self.task_state.append(state,state)
            self.task_state.set_active(0);row.pack_start(self.task_state,False,False,0);self.controls.append(self.task_state)
            self.button(row,"Set state",self.set_task)
            row=self.row(p);self.file_path=self.entry(row,"Relative file or Python test path")
            self.button(row,"Read",self.read_file);self.button(row,"Files",self.files);self.button(row,"Run test",self.run_test)
            row=self.row(p);self.button(row,"Preview replacement",lambda *_:self.edit(False));self.button(row,"Review & apply",lambda *_:self.edit(True))
            p.pack_start(self.label("Read or type replacement text below. Review & apply always requires a separate approval.","luna-hint"),False,False,0)
            self.editor=self.output(p,True,160);self.controls.append(self.editor)
            self.project_output=self.output(p,False,100)
        def project_work(self,fn,done=None,message="Reading project…"):
            try:name=self.project_name()
            except ValueError as exc:self.status.set_text(str(exc));return
            self.work(lambda:fn(name),done or (lambda r,e:self.set_text(self.project_output,formatted(r)) if not e else None),message)
        def register_project(self,*_):
            name=self.name.get_text().strip();path=self.path.get_text().strip()
            def done(result,error):
                if not error:self.reload_projects(name);self.set_text(self.project_output,formatted(result))
            self.work(lambda:projects.register(self.memory,name,path),done,"Registering repository…")
        def add_task(self,*_):
            title=self.task_title.get_text()
            self.project_work(lambda n:{"task_id":projects.add_task(self.memory,n,title)})
        def show_tasks(self,*_):
            self.project_work(lambda n:projects.tasks(self.memory,n))
        def set_task(self,*_):
            ident=self.task_id.get_text().strip();state=self.task_state.get_active_id()
            def change(name):
                if not any(t["id"]==ident for t in projects.tasks(self.memory,name)):raise ValueError("Task not in selected project")
                projects.change_task(self.memory,ident,state);return projects.tasks(self.memory,name)
            self.project_work(change)
        def files(self,*_):
            self.project_work(lambda n:actions.list_files(self.memory,n))
        def read_file(self,*_):
            path=self.file_path.get_text()
            self.project_work(lambda n:actions.read(self.memory,n,path),lambda r,e:self.set_text(self.editor,r) if not e else None)
        def approval(self,ident,preview):
            event=threading.Event();decision=[False]
            def dialog():
                d=Gtk.Dialog(title="Approve this exact action",transient_for=self.win,modal=True)
                d.set_default_size(750,480);d.add_button("Cancel",Gtk.ResponseType.CANCEL);d.add_button("Approve action",Gtk.ResponseType.OK)
                box=d.get_content_area();box.set_border_width(12)
                box.pack_start(self.label("Action ID: "+ident,"luna-heading"),False,False,0)
                v=self.output(box);self.set_text(v,preview);d.show_all()
                try:decision[0]=d.run()==Gtk.ResponseType.OK
                finally:d.destroy();event.set()
                return False
            GLib.idle_add(dialog);event.wait();return decision[0]
        def notify_outcome(self,message):
            if self.win.is_active():return
            try:
                proc=subprocess.Popen(["notify-send","Luna",message],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                threading.Thread(target=proc.wait,daemon=True).start()
            except OSError:pass
        def edit(self,apply):
            path=self.file_path.get_text();data=self.text(self.editor).encode()
            self.project_work(lambda n:actions.edit(self.memory,n,path,data,self.approval if apply else None),lambda r,e:self.set_text(self.project_output,r.get("preview") or formatted(r)) if not e else None,message="Preparing exact file preview…")
        def run_test(self,*_):
            path=self.file_path.get_text()
            def done(result,error):
                if not error:
                    self.set_text(self.project_output,formatted(result))
                    if result["state"]!="cancelled":self.notify_outcome("Test finished. Review Activity for the outcome.")
            self.project_work(lambda n:actions.test(self.memory,n,path,30,self.approval),done,message="Preparing isolated test…")
        def build_activity(self):
            p=self.page("activity","Activity","Recorded action outcomes. Interrupted operations are never replayed.")
            row=self.row(p);self.button(row,"Refresh activity",self.show_activity)
            self.activity_view=self.output(p)
        def show_activity(self,*_):
            try:name=self.project_name()
            except ValueError as exc:self.status.set_text(str(exc));return
            self.work(lambda:actions.activity(self.memory,name),lambda r,e:self.set_text(self.activity_view,formatted(r)) if not e else None)
        def build_memory(self):
            p=self.page("memory","Memory","Opt-in local conversations. Never submit passwords or credentials.")
            row=self.row(p);self.saved=Gtk.ComboBoxText();row.pack_start(self.saved,True,True,0);self.controls.append(self.saved)
            self.button(row,"Refresh",lambda *_:self.reload_memory())
            self.button(row,"View",self.view_saved);self.button(row,"Resume",self.resume_saved);self.button(row,"Delete",self.delete_saved)
            row=self.row(p)
            self.button(row,"Consolidated memories",self.show_consolidated)
            self.button(row,"Add memory note",self.add_memory_note)
            self.button(row,"Learning",self.show_learning)
            self.memory_view=self.output(p)
        def show_learning(self,*_):
            pid=self.project_id();scope=self.project.get_active_id() or "Unscoped"
            self.stack.set_visible_child_name("memory")
            self.work(lambda:learning.listing(self.memory,pid),lambda r,e:self.set_text(self.memory_view,
                "APPROVED LEARNING · "+scope+"\n"+formatted(r)+"\nDelete the learning-note session to remove all its revisions." if not e else e),"Reading approved lessons…")
        def teach_luna(self,*_):
            pid=self.project_id();scope=self.project.get_active_id() or "Unscoped"
            d=Gtk.Dialog(title="Teach Luna explicitly",transient_for=self.win,modal=True)
            d.add_button("Cancel",Gtk.ResponseType.CANCEL);d.add_button("Save lesson",Gtk.ResponseType.OK)
            box=d.get_content_area();box.set_border_width(14)
            box.pack_start(self.label("Scope: "+scope+" · No automatic training"),False,False,4)
            kind=Gtk.ComboBoxText();kind.append("correction","Topic correction");kind.append("style","Response style");kind.set_active(0)
            box.pack_start(kind,False,False,4)
            topic=Gtk.Entry();topic.set_placeholder_text("Topic, e.g. database");topic.set_max_length(64)
            value=Gtk.Entry();value.set_placeholder_text("Corrected fact or preference");value.set_max_length(300)
            style=Gtk.ComboBoxText()
            for item in learning.STYLES:style.append(item,item.capitalize())
            style.set_active(0)
            for field in (topic,value,style):box.pack_start(field,False,False,4)
            def changed(*_):
                correction=kind.get_active_id()=="correction";topic.set_sensitive(correction);value.set_sensitive(correction);style.set_sensitive(not correction)
            kind.connect("changed",changed);d.show_all();changed()
            approved=d.run()==Gtk.ResponseType.OK
            fields=("style","response",style.get_active_id()) if kind.get_active_id()=="style" else ("correction",topic.get_text(),value.get_text())
            d.destroy()
            if not approved:return
            try:learning.teach(self.memory,*fields,pid)
            except ValueError as exc:self.status.set_text(str(exc));return
            self.reload_memory();self.status.set_text("Lesson saved. Enable Use approved learning in Chat to apply it.")
        def show_consolidated(self,*_):
            pid=self.project_id();scope=self.project.get_active_id() or "Unscoped"
            def done(report,error):
                if error:return
                lines=["CONSOLIDATED MEMORY · "+scope,
                       f'{report["explicit_notes"]} notes · {report["duplicates"]} duplicates · {report["conflicts"]} unresolved conflicts',"",report["note"],""]
                for group in report["groups"]:
                    lines.append(group["kind"].upper()+" · "+group["key"]+" · "+group["state"])
                    for v in group["variants"]:
                        lines.append(f'  {v["value"]}  (sources: {v["count"]}; latest session {v["latest_session"]})')
                    lines.append("")
                if not report["groups"]:lines.append("No explicit keyed notes in this scope. Add one or save a conversation containing Fact: key = value.")
                if report["truncated"]:lines.append("Scan limit reached; older notes may not be shown.")
                self.set_text(self.memory_view,"\n".join(lines))
            self.work(lambda:consolidation.report(self.memory,pid),done,"Consolidating saved statements…")
        def add_memory_note(self,*_):
            d=Gtk.Dialog(title="Save explicit memory note",transient_for=self.win,modal=True)
            d.add_button("Cancel",Gtk.ResponseType.CANCEL);d.add_button("Save note",Gtk.ResponseType.OK)
            box=d.get_content_area();box.set_border_width(14)
            box.pack_start(self.label("Scope: "+(self.project.get_active_id() or "Unscoped")),False,False,4)
            kind=Gtk.ComboBoxText()
            for k in consolidation.KINDS:kind.append(k,k.capitalize())
            kind.set_active(0);box.pack_start(kind,False,False,4)
            key=Gtk.Entry();key.set_placeholder_text("Key, e.g. editor");key.set_max_length(64);box.pack_start(key,False,False,4)
            value=Gtk.Entry();value.set_placeholder_text("Value, e.g. VS Code");value.set_max_length(300);box.pack_start(value,False,False,4)
            d.show_all();approved=d.run()==Gtk.ResponseType.OK
            fields=(kind.get_active_id(),key.get_text(),value.get_text());d.destroy()
            if not approved:return
            try:consolidation.add(self.memory,*fields,self.project_id())
            except ValueError as exc:self.status.set_text(str(exc));return
            self.reload_memory();self.show_consolidated()

        def reload_memory(self):
            old=self.saved.get_active_id();self.saved.remove_all()
            for row in self.memory.sessions():
                self.saved.append(row["id"],row["created"]+" · "+row["model"]+" · "+str(row["messages"])+" messages")
            if not old or not self.saved.set_active_id(old):self.saved.set_active(0)
        def view_saved(self,*_):
            ident=self.saved.get_active_id()
            if ident:self.set_text(self.memory_view,formatted(self.memory.history(ident,100)))
        def resume_saved(self,*_):
            ident=self.saved.get_active_id()
            if not ident:return
            session=self.memory.session(ident)
            if session["model"] in ("memory-note",learning.MODEL):self.status.set_text("Memory notes cannot be resumed as chats.");return
            name=next((p["name"] for p in projects.projects(self.memory) if projects.project(self.memory,p["name"])["id"]==session["project_id"]), "")
            if not self.project.set_active_id(name):self.status.set_text("Saved project unavailable");return
            self.chat_project=session["project_id"];self.session=ident
            self.chat_history=self.memory.history(ident);self.remember.set_active(True)
            self.last_answer=next((r["content"] for r in reversed(self.chat_history) if r["role"]=="assistant"),"")
            if not self.model.set_active_id(session["model"]):self.model.set_active(-1)
            self.set_text(self.chat,"\n\n".join(r["role"].upper()+"\n"+r["content"] for r in self.memory.history(ident,100)))
            self.stack.set_visible_child_name("chat");self.update_enabled()
        def delete_saved(self,*_):
            ident=self.saved.get_active_id()
            if not ident:return
            d=Gtk.MessageDialog(transient_for=self.win,modal=True,message_type=Gtk.MessageType.QUESTION,buttons=Gtk.ButtonsType.OK_CANCEL,text="Delete this saved conversation?")
            approved=d.run()==Gtk.ResponseType.OK;d.destroy()
            if approved:
                self.memory.delete(ident)
                if self.session==ident:self.new_chat()
                self.reload_memory();self.set_text(self.memory_view,"Conversation deleted.")
        def build_settings(self):
            p=self.page("settings","Settings","Local Ollama only. No model downloads or automatic tool execution.")
            row=self.row(p);row.pack_start(self.label("Model"),False,False,0);self.model=Gtk.ComboBoxText();row.pack_start(self.model,True,True,0);self.controls.append(self.model)
            self.model.connect("changed",lambda *_:self.update_enabled())
            self.button(row,"Connect / refresh",lambda *_:self.refresh_backend())
            self.button(row,"Start local backend",self.start_backend)
            row=self.row(p);self.button(row,"Enable login startup",lambda *_:self.set_startup("enable"))
            self.button(row,"Disable login startup",lambda *_:self.set_startup("disable"))
            self.service_label=self.label("Startup status not checked","luna-hint");p.pack_start(self.service_label,False,False,0)
            self.button(row,"Check service",self.check_service)
            for key,label,default,low,high in (("context","Context tokens",2048,512,4096),("predict","Output tokens",256,1,1024),("timeout","Timeout seconds",120,5,300),("keep_alive","Keep model warm (seconds)",default_retention(),0,60)):
                row=self.row(p);row.pack_start(self.label(label),True,True,0);spin=Gtk.SpinButton.new_with_range(low,high,1)
                try:value=int(self.memory.get(key,default))
                except ValueError:value=default
                spin.set_value(max(low,min(high,value)));row.pack_end(spin,False,False,0);setattr(self,key,spin);self.controls.append(spin)
            row=self.row(p);self.button(row,"Save preferences",self.save_settings)
            p.pack_start(self.label("Memory: "+str(self.memory.path),"luna-hint"),False,False,0)
            p.pack_start(self.label("Permissions: interactive approval for edits and tests. No arbitrary shell, commits or pushes. Browser analysis is read-only.","luna-hint"),False,False,0)
            p.pack_start(self.label("Wake word · Luna (offline)","luna-heading"),False,False,0)
            p.pack_start(self.label("Say Luna or Hey Luna to open or focus this workspace. Wake listening pauses in the foreground, while busy, or while locked. No wake audio or transcripts are saved.","luna-hint"),False,False,0)
            row=self.row(p);self.button(row,"Enable wake word",lambda *_:self.change_wake("enable"))
            self.button(row,"Disable wake word",lambda *_:self.change_wake("disable"))
            self.button(row,"Refresh wake status",lambda *_:self.refresh_wake())
            self.wake_diagnostics=self.label("Wake microphone diagnostics not checked","luna-hint")
            p.pack_start(self.wake_diagnostics,False,False,0)

            self.wake_followup=Gtk.CheckButton(label="Record a 5-second command after wake (review before Send)")
            self.wake_followup.set_active(self.memory.get("wake_followup","0")=="1")
            self.wake_followup.connect("toggled",lambda w:self.memory.set("wake_followup","1" if w.get_active() else "0"))
            p.pack_start(self.wake_followup,False,False,0);self.controls.append(self.wake_followup)

            p.pack_start(self.label("Offline voice · Piper neural / eSpeak fallback","luna-heading"),False,False,0)
            row=self.row(p);self.voice_choice=Gtk.ComboBoxText()
            for key,label in voice.VOICES.items():self.voice_choice.append(key,label)
            if not self.voice_choice.set_active_id(self.memory.get("voice",voice.DEFAULT)):self.voice_choice.set_active(0)
            row.pack_start(self.voice_choice,True,True,0);self.controls.append(self.voice_choice)
            self.voice_rate=Gtk.SpinButton.new_with_range(120,220,5)
            try:rate=int(self.memory.get("voice_rate",165))
            except ValueError:rate=165
            self.voice_rate.set_value(max(120,min(220,rate)));row.pack_start(self.voice_rate,False,False,0);self.controls.append(self.voice_rate)
            self.button(row,"Test voice",lambda *_:self.speak("Hello, I am Luna. Your local GhostOS assistant."))
            self.auto_voice=Gtk.CheckButton(label="Read new replies aloud (may expose private text nearby)")
            self.auto_voice.set_active(self.memory.get("auto_voice","0")=="1");p.pack_start(self.auto_voice,False,False,0);self.controls.append(self.auto_voice)
            p.pack_start(self.label("Voice available" if voice.available() else "Offline audio dependencies missing","luna-hint"),False,False,0)
        def cancel_current(self,*_):
            if self.voice_loop.active:self.stop_voice_loop(reason="Voice session cancelled.")
            elif self.cancel:self.cancel.cancel()
        def voice_foreground(self):
            return bool(self.win and self.win.is_active() and self.win.get_mapped() and self.stack.get_visible_child_name()=="chat")
        def voice_loop_tick(self):
            if not self.win:return False
            if self.voice_loop.active:
                if not self.voice_foreground():self.stop_voice_loop(reason="Voice session stopped: window not in foreground.")
                elif self.voice_loop.expired():self.stop_voice_loop(reason="Voice session limit reached. Microphone closed.")
            return True
        def stop_voice_loop(self,*_,reason="Voice session stopped."):
            if not self.voice_loop.active:return
            if self.voice_loop.state=="review":self.prompt.set_text("")
            self.voice_loop.stop();self.voice_conversation=None;self.voice_turn=False;self.pending_wake=False
            if self.busy:self.voice_stop_reason=reason
            if self.cancel:self.cancel.cancel()
            self.set_busy_marker(self.busy);self.update_enabled();self.status.set_text(reason)
        def start_voice_loop(self,*_):
            if self.busy or self.voice_loop.active:return
            if not self.voice_foreground():self.status.set_text("Focus the Chat window first.");return
            if self.prompt.get_text().strip():self.status.set_text("Send or clear the existing draft first.");return
            model=self.model.get_active_id()
            if not model:self.status.set_text("Use Start / refresh AI before beginning a voice session.");return
            project=self.project_id()
            if self.chat_history and self.chat_project!=project:
                self.status.set_text("Start a new chat or restore its original project.");return
            if self.session and self.memory.session(self.session)["model"]!=model:
                self.status.set_text("Start a new chat before changing models.");return
            if self.include_project.get_active():
                self.status.set_text("Voice sessions use saved recall and learning only; uncheck Include project context first.");return
            d=Gtk.MessageDialog(transient_for=self.win,modal=True,message_type=Gtk.MessageType.QUESTION,
                buttons=Gtk.ButtonsType.OK_CANCEL,text="Start a reviewed voice session?")
            d.format_secondary_text("Records 5-second turns, speaks completed replies aloud, then records again. Review each transcript and press Send. Stops on focus loss, failure, inactivity, 10 turns or 10 minutes. No audio files saved. Local chat only.")
            approved=d.run()==Gtk.ResponseType.OK;d.destroy()
            if not approved:return
            self.begin_voice_loop(model,project)
        def begin_voice_loop(self,model,project):
            self.voice_conversation=conversation.Conversation(self.memory,self.backend,model,project,
                self.remember.get_active(),self.recall.get_active(),self.reasoning_mode.get_active_id() or "auto",
                self.voice_choice.get_active_id(),self.voice_rate.get_value_as_int(),self.use_learning.get_active())
            self.voice_conversation.history=self.chat_history[:];self.voice_conversation.session=self.session
            self.chat_project=project;self.voice_turn=False;self.pending_wake=False
            token=self.voice_loop.begin();self.set_busy_marker(True);self.update_enabled();self.capture_voice_loop(token)
        def capture_voice_loop(self,token):
            if not self.voice_loop.valid(token,"recording"):return False
            if self.busy or self.voice_loop.expired() or not self.voice_foreground():
                self.stop_voice_loop(reason="Voice session ended before recording.");return False
            listener=stt.Listener()
            def done(text,error):
                if not self.voice_loop.valid(token,"recording"):return
                if error or not self.voice_foreground():
                    self.stop_voice_loop(reason="Voice session ended: "+(error or "focus lost"));return
                if self.voice_loop.transition(token,"review"):
                    self.prompt.set_text(text);self.update_enabled();self.prompt.grab_focus()
                    self.status.set_text("Voice session · review or edit transcript, then Send. Stop session to discard.")
            self.work(lambda:voice_loop.capture(listener,5),done,"Voice session · waiting for microphone, then recording 5 seconds…",listener)
            return False
        def send_voice_loop(self):
            token=self.voice_loop.generation
            if not self.voice_loop.valid(token,"review"):return
            if not self.voice_foreground() or self.voice_loop.expired():
                self.stop_voice_loop(reason="Voice session expired or lost focus.");return
            prompt=self.prompt.get_text().strip()
            from .memory import safe_text
            if not prompt or not safe_text(prompt):
                self.status.set_text("Enter a non-sensitive transcript or stop the session.");return
            session=self.voice_conversation
            self.voice_loop.transition(token,"thinking");self.prompt.set_text("")
            self.append(self.chat,"\nYOU · VOICE\n"+prompt+"\n\nLUNA\n")
            cancellation=Cancellation()
            def emit(text):
                def show():
                    if self.voice_loop.valid(token,"thinking"):self.append(self.chat,text)
                    return False
                GLib.idle_add(show)
            def done(result,error):
                if not self.voice_loop.valid(token,"thinking"):return
                if error:
                    self.append(self.chat,"\n[Incomplete reply]\n")
                    self.stop_voice_loop(reason="Voice session ended: "+error);return
                self.session=session.session;self.chat_history=session.history[:]
                self.chat_metrics.set_text(inference_summary("reason" if result["metrics"].get("reasoning") else "fast",result["metrics"]))
                self.last_answer=result["answer"];self.append(self.chat,"\n");self.reload_memory()
                if not result["speakable"] or not self.voice_foreground():
                    self.stop_voice_loop(reason="Reply not spoken; voice session ended.");return
                self.voice_loop.transition(token,"speaking")
                speaker=voice.Speech()
                def spoken(_,error):
                    if not self.voice_loop.valid(token,"speaking"):return
                    if error:
                        self.stop_voice_loop(reason="Voice session ended: "+error);return
                    self.voice_loop.transition(token,"cooldown")
                    if self.voice_loop.expired():
                        self.stop_voice_loop(reason="Voice session limit reached.");return
                    self.status.set_text("Voice session · waiting for playback echo to settle…")
                    def again():
                        if self.voice_loop.transition(token,"recording"):self.capture_voice_loop(token)
                        return False
                    GLib.timeout_add(750,again)
                self.work(lambda:speaker.speak(result["answer"],session.voice_name,session.rate),spoken,"Voice session · speaking locally…",speaker)
            self.work(lambda:session.reply(prompt,emit=emit,cancel=cancellation),done,"Voice session · generating locally…",cancellation)
        def listen(self,*_):
            if self.busy or self.voice_loop.active:return
            listener=stt.Listener()
            def done(text,error):
                if not error:
                    self.prompt.set_text(text);self.voice_turn=True
                    self.status.set_text("Review the transcript and press Send yourself.")
            self.work(lambda:listener.listen(5),done,"Recording microphone for 5 seconds… Cancel to stop.",cancel=listener)
        def speak_reply(self,*_):
            self.speak(self.last_answer)
        def speak(self,text):
            if not text:self.status.set_text("No reply to speak.");return
            speaker=voice.Speech();name=self.voice_choice.get_active_id();rate=self.voice_rate.get_value_as_int()
            self.work(lambda:speaker.speak(text,name,rate),message="Speaking locally… Cancel to stop.",cancel=speaker)

        def check_service(self,*_):
            def done(result,error):
                self.service_label.set_text(error or ("Login startup: "+result["state"]+" · service: "+result["service"]))
            def query():
                result=service.startup("status")
                try:result["service"]=service.request("status")["service"]
                except ValueError:result["service"]="unavailable"
                return result
            self.work(query,done,"Checking startup…")
        def set_startup(self,operation):
            def done(result,error):
                if not error:self.service_label.set_text("Login startup: "+("enabled" if result["enabled"] else "disabled"))
            self.work(lambda:service.startup(operation),done,"Updating login service…")
        def start_backend(self,*_):
            def done(result,error):
                if error:return
                if result.get("error"):self.status.set_text(result["error"]);return
                self.refresh_backend()
            self.work(lambda:service.request("start-backend"),done,"Starting local Ollama on demand…")
        def refresh_backend(self,start=True):
            def done(rows,error):
                old=self.model.get_active_id() or self.memory.get("model","")
                self.model.remove_all()
                for name,size in rows or []:self.model.append(name,f"{name} · {size/1024**3:.2f} GiB")
                if not old or not self.model.set_active_id(old):self.model.set_active(0)
                self.backend_label.set_text("Ollama unavailable — start the local server" if error else f"Ollama connected · {len(rows)} eligible models")
                self.update_enabled()
            self.work(lambda:service.ensure_backend(self.backend) if start else self.backend.models(),done,"Connecting to local backend…")
        def save_settings(self,*_):
            model=self.model.get_active_id()
            if model:self.memory.set("model",model)
            for key in ("context","predict","timeout","keep_alive"):self.memory.set(key,getattr(self,key).get_value_as_int())
            self.memory.set("reasoning_mode",self.reasoning_mode.get_active_id() or "auto")
            self.memory.set("voice",self.voice_choice.get_active_id())
            self.memory.set("voice_rate",self.voice_rate.get_value_as_int())
            self.memory.set("auto_voice","1" if self.auto_voice.get_active() else "0")
            self.status.set_text("Preferences saved.")
    return Workspace()

def run(wake_open=False):
    import gi
    gi.require_version("Gtk","3.0");gi.require_version("Gdk","3.0")
    from gi.repository import Gtk,Gdk,Gio,GLib
    return make_app(Gtk,Gdk,Gio,GLib,wake_open=wake_open).run([])
