#!/usr/bin/env python3
"""Native GhostOS panel preview and explicit experimental session trial."""
import datetime
import json
import os
from pathlib import Path
import subprocess
import threading
import sys
import signal
sys.dont_write_bytecode=True
from design import tokens,stylesheet
from native_services import snapshot as service_snapshot,action_command,perform,move_window,privacy
from native_events import QueryCache,BusEvents,WorkspaceFeed
from native_capture import CaptureMonitor
from native_state import Sampler,workspace_snapshot,monitor_state,running_apps,command,apply_control,percentage,focus_window,ResumeDetector

CONFIG=Path(os.environ.get("XDG_CONFIG_HOME") or Path.home()/".config")/"ghostos"
ACTIONS={
    "applications":("ghost-command","--overview"),
    "windows":("ghost-command","--windows"),
    "settings":("ghost-command","--center"),
    "notifications":("ghost-command","--notifications"),
    "network":("ghost-command","--network"),
    "battery":("ghost-command","--battery"),
    "audio":("pavucontrol",),
    "theme":("ghost-theme","menu"),
    "sidebar":("ghost-sidebar","preview"),
    "lock":("hyprlock",),
    "power":("ghost-power",),
    "persist":("ghost-shell","persist-native"),
    "terminal":("kitty","--single-instance","--instance-group","ghostos-hyde-console"),
    "files":("dolphin",),"browser":("firefox",),"bluetooth":("blueman-manager",),
    "clipboard":("bash",str(CONFIG/"desktop-actions.sh"),"clipboard"),
    "capture":("bash",str(CONFIG/"desktop-actions.sh"),"capture-save"),
    "shield":("ghost-shield",),"wallpaper":("ghost-wallpaper","next"),
    "monitor":("kitty","btop"),"disk":("kitty","--hold","df","-h","/"),
}
def workspace_command(index):
    if type(index) is not int or not 1<=index<=10:raise ValueError("Invalid workspace")
    return ["hyprctl","dispatch",f'hl.dsp.focus({{ workspace = "{index}" }})']

def run(native=False):
    import gi
    gi.require_version("Gtk","3.0");gi.require_version("GtkLayerShell","0.1")
    from gi.repository import Gtk,Gdk,Gio,GLib,GdkPixbuf,GtkLayerShell as Layer
    if not Layer.is_supported():return 2
    # One bounded asynchronous telemetry poll for all outputs; GTK never waits for commands.
    panels={};tray=None;idle=None;compositor_idle=None
    def idle_changed():
        for panel in list(panels.values()):panel.update_idle()
    if native:
        try:
            from native_idle import IdleLease
            idle=IdleLease(Gio.bus_get_sync(Gio.BusType.SYSTEM,None),idle_changed)
        except GLib.Error:pass
    def compositor_changed():
        for panel in list(panels.values()):panel.update_compositor_idle()
    def ensure_compositor_idle():
        nonlocal compositor_idle
        if native and compositor_idle is None:
            try:
                from native_wayland import CompositorIdle
                compositor_idle=CompositorIdle(Gdk.Display.get_default(),compositor_changed)
            except (OSError,ValueError,RuntimeError,AttributeError):pass
    def tray_changed():
        for panel in list(panels.values()):panel.update_tray()
    if native:
        try:
            from native_tray import Tray
            tray=Tray(tray_changed)
        except GLib.Error:pass
    polling=False;changing=False;sampler=Sampler();latest={};reset_pending=False;telemetry_dirty=False;cache=QueryCache(command)
    full_pending=False
    def collect(full=False):
        nonlocal polling,reset_pending,telemetry_dirty,full_pending
        full_pending=full_pending or full
        if polling or changing:telemetry_dirty=True;return True
        telemetry_dirty=False
        if reset_pending:sampler.reset();reset_pending=False
        polling=True
        sample_full=full_pending or any(p.quick_menu.get_mapped() for p in list(panels.values()))
        full_pending=False
        def worker():
            try:data=sampler.sample(query=cache,full=sample_full)
            except Exception:data={}
            GLib.idle_add(deliver,data)
        threading.Thread(target=worker,daemon=True).start()
        return True
    def deliver(data):
        nonlocal polling
        polling=False
        if reset_pending or telemetry_dirty:collect();return False
        latest.clear();latest.update(data)
        for panel in list(panels.values()):panel.update_telemetry(data)
        return False
    def adjust(kind,step):
        nonlocal changing
        if polling or changing:return
        current=percentage(latest.get("audio" if kind=="volume" else kind))
        if current is None:return
        value=None if step=="mute" else max(5 if kind=="brightness" else 0,min(100,current+step))
        action="mute" if step=="mute" else kind
        changing=True
        for panel in list(panels.values()):
            if panel.quick_built:panel.control_status.set_text("Applying…")
        def work():
            ok=apply_control(action,value)
            GLib.idle_add(finished,ok)
        def finished(ok):
            nonlocal changing
            changing=False
            cache.invalidate("audio","brightness")
            for panel in list(panels.values()):
                if panel.quick_built:panel.control_status.set_text("" if ok else "Control unavailable")
            collect(full=True)
            return False
        threading.Thread(target=work,daemon=True).start()
    service_busy=False;service_data={};service_generation=0;service_action_busy=False
    capture_state=None
    def deliver_capture(data,available):
        nonlocal capture_state
        capture_state=data if available else None
        for panel in list(panels.values()):panel.update_privacy(capture_state)
    capture=CaptureMonitor(deliver_capture)
    def collect_services(force=False):
        nonlocal service_busy
        if not force and not any(p.quick_menu.get_mapped() for p in panels.values()) and os.environ.get("GHOST_NATIVE_TRACE")!="1":return True
        if service_busy or service_action_busy:return True
        service_busy=True;generation=service_generation
        def worker():
            try:data=service_snapshot(query=cache,include_privacy=False)
            except Exception:data={}
            GLib.idle_add(deliver_services,data,generation)
        threading.Thread(target=worker,daemon=True).start()
        return True
    def deliver_services(data,generation):
        nonlocal service_busy
        service_busy=False
        if generation!=service_generation:collect_services();return False
        service_data.clear();service_data.update(data)
        service_data["privacy"]=capture_state
        for panel in list(panels.values()):panel.update_services(data)
        return False
    def service_action(kind,value=None):
        nonlocal service_generation,service_action_busy
        if service_action_busy:return
        if kind=="power" and value not in service_data.get("profiles",[]):return
        if kind=="dnd" and service_data.get("paused") is None:return
        if kind=="mic-mute" and (polling or percentage(latest.get("microphone")) is None):return
        try:argv=action_command(kind,value,service_data.get("media",{}).get("player"))
        except ValueError:return
        service_action_busy=True;service_generation+=1
        def work():GLib.idle_add(done,perform(argv))
        def done(ok):
            nonlocal service_action_busy
            service_action_busy=False
            cache.invalidate("media","power","notices","audio")
            collect(full=True)
            for panel in list(panels.values()):
                if panel.quick_built:panel.control_status.set_text("" if ok else "Action unavailable")
            collect_services();return False
        threading.Thread(target=work,daemon=True).start()
    def changed(groups):
        nonlocal service_generation
        cache.invalidate(*groups)
        if set(groups)&{"audio","brightness","network","bluetooth","battery"}:collect(full=any(p.quick_menu.get_mapped() for p in panels.values()))
        if set(groups)&{"media","power","notices"}:
            service_generation+=1;collect_services()
    events=BusEvents(changed)
    workspace_busy=False;workspace_dirty=False
    def collect_workspaces():
        nonlocal workspace_busy,workspace_dirty
        if workspace_busy:workspace_dirty=True;return
        workspace_busy=True
        def worker():
            monitors,spaces=workspace_snapshot()
            try:clients=json.loads(command("hyprctl","-j","clients"))
            except ValueError:clients=[]
            GLib.idle_add(deliver_workspaces,monitors,spaces,clients)
        threading.Thread(target=worker,daemon=True).start()
    def deliver_workspaces(monitors,spaces,clients):
        nonlocal workspace_busy,workspace_dirty
        workspace_busy=False
        for panel in list(panels.values()):
            g=panel.output.get_geometry()
            name,active,occupied=monitor_state((g.x,g.y,g.width,g.height),monitors,spaces)
            ident=next((m.get("id") for m in monitors if isinstance(m,dict) and m.get("name")==name),None)
            panel.update(name,active,occupied,running_apps(clients,ident))
        if workspace_dirty:workspace_dirty=False;feed.request()
        return False
    feed=WorkspaceFeed(collect_workspaces)
    css=Gtk.CssProvider();style_data=None
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(),css,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    class Panel:
        def __init__(self,monitor):
            self.telemetry_state=None;self.services_state=None;self.privacy_state=object();self.workspace_state=None;self.app_rows=None;self.tray_rows=None;self.notice_rows=None;self.output=monitor;self.closed=False;self.pending=False;self.dirty=False;self.events=None;self.watch=0;self.tick_source=0
            self.css=css
            self.win=Gtk.Window();self.win.set_name("ghost-native-panel");self.win.set_decorated(False)
            self.win.set_resizable(False);self.win.set_accept_focus(False)
            Layer.init_for_window(self.win);Layer.set_monitor(self.win,monitor);Layer.set_namespace(self.win,"ghost-native" if native else "ghost-native-preview")
            Layer.set_layer(self.win,Layer.Layer.TOP if native else Layer.Layer.OVERLAY)
            for edge in (Layer.Edge.BOTTOM,Layer.Edge.LEFT,Layer.Edge.RIGHT):Layer.set_anchor(self.win,edge,True)
            Layer.set_margin(self.win,Layer.Edge.BOTTOM,8);Layer.set_margin(self.win,Layer.Edge.LEFT,12);Layer.set_margin(self.win,Layer.Edge.RIGHT,12)
            if native:
                Layer.auto_exclusive_zone_enable(self.win)
                Layer.set_keyboard_mode(self.win,Layer.KeyboardMode.ON_DEMAND)
                self.win.set_accept_focus(True)
            else:
                Layer.set_exclusive_zone(self.win,0);Layer.set_keyboard_mode(self.win,Layer.KeyboardMode.NONE)
            self.win.connect("destroy",self.cleanup)
            self.popovers=[];self.drop_widgets={};self.drag_widgets=[]
            def key_pressed(_window,event):
                if event.keyval!=Gdk.KEY_Escape:return False
                for popover in self.popovers:
                    if popover.get_visible():popover.popdown();return True
                return False
            self.win.connect("key-press-event",key_pressed)
            if os.environ.get("GHOST_NATIVE_TRACE")=="1":
                self.win.connect("set-focus",lambda w,widget:print("GHOST_NATIVE_FOCUS "+json.dumps({"name":widget.get_accessible().get_name() if widget else None}),flush=True))
            # Compact controls fit narrow outputs; less-used actions are in a popover.
            root=Gtk.Box(spacing=4);root.set_border_width(4);self.win.add(root)
            left=Gtk.Box(spacing=3);middle=Gtk.Box(spacing=3);right=Gtk.Box(spacing=3)
            root.pack_start(left,False,False,0);root.set_center_widget(middle);root.pack_end(right,False,False,0)
            self.button(left,"Apps","applications","Application launcher")
            self.apps=Gtk.MenuButton(label="Win");self.apps.set_tooltip_text("Running applications");self.apps.get_accessible().set_name("Running applications")
            self.app_menu=Gtk.Popover.new(self.apps);self.apps.set_popover(self.app_menu);self.popovers.append(self.app_menu)
            self.app_list=None;self.app_rendered=None
            self.app_menu.add(Gtk.Label(label="Loading windows…"));self.app_menu.get_child().show()
            self.app_menu.connect("map",self.build_apps)
            self.app_menu.connect("unmap",lambda *_:GLib.timeout_add(100,self.trace_layout))
            left.pack_start(self.apps,False,False,0)
            self.workspaces={}
            for i in range(1,6):
                b=Gtk.Button(label=str(i));b.set_tooltip_text("Workspace "+str(i));b.get_accessible().set_name("Workspace "+str(i))
                b.connect("clicked",lambda _,n=i:self.launch(workspace_command(n)))
                left.pack_start(b,False,False,0);self.workspaces[i]=b
            self.clock=Gtk.MenuButton();self.clock.set_tooltip_text("Calendar");self.clock.get_accessible().set_name("Calendar")
            calendar=Gtk.Popover.new(self.clock);calendar.add(Gtk.Label(label="Calendar"));calendar.get_child().show()
            def build_calendar(widget):
                child=widget.get_child()
                if isinstance(child,Gtk.Calendar):return
                widget.remove(child);widget.add(Gtk.Calendar());widget.get_child().show_all()
                self.trace_lazy("calendar")
            calendar.connect("map",build_calendar)
            self.clock.set_popover(calendar);self.popovers.append(calendar);middle.pack_start(self.clock,False,False,0)
            self.battery=self.button(right,"Power","battery","Battery and charging")
            quick=Gtk.MenuButton(label="Menu");self.quick=quick;quick.set_tooltip_text("Quick settings and desktop controls");quick.get_accessible().set_name("Quick settings and desktop controls")
            self.quick_built=False
            self.quick_menu=Gtk.Popover.new(quick);self.quick_menu.add(Gtk.Label(label="Loading settings…"));self.quick_menu.get_child().show()
            quick.set_popover(self.quick_menu);self.popovers.append(self.quick_menu)
            self.quick_menu.connect("map",self.build_quick)
            self.quick_menu.connect("unmap",lambda *_:GLib.timeout_add(100,self.trace_layout))
            right.pack_start(quick,False,False,0)
            self.win.connect("map",lambda w:compositor_idle.add(w) if compositor_idle else None)
            self.win.connect("unmap",lambda w:compositor_idle.remove(w) if compositor_idle else None)
            self.refresh_theme()
            self.win.show_all();self.tick();self.refresh_workspaces()
            self.tick_source=GLib.timeout_add_seconds(15,self.tick)
        def trace_lazy(self,kind):
            if os.environ.get("GHOST_NATIVE_TRACE")=="1":print("GHOST_NATIVE_LAZY "+json.dumps({"kind":kind}),flush=True)
        def build_apps(self,app_menu):
            if self.app_list is None:
                app_menu.remove(app_menu.get_child())
                self.app_list=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=3)
                app_scroll=Gtk.ScrolledWindow();app_scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
                app_scroll.set_min_content_width(220);app_scroll.set_max_content_height(280);app_scroll.set_propagate_natural_height(True)
                app_scroll.add(self.app_list)
                app_content=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=3);app_content.pack_start(app_scroll,True,True,0)
                app_content.pack_start(Gtk.Label(label="Drag a window to a workspace"),False,False,0)
                # In-panel workspace drag uses one GTK gesture, not a compositor
                # data-device grab that can dismiss a modal popover mid-drag.
                for start in (1,6):
                    drop_row=Gtk.Box(spacing=3);app_content.pack_start(drop_row,False,False,0)
                    for index in range(start,start+5):
                        target=Gtk.Button(label=str(index))
                        target.get_accessible().set_name("Drop window on workspace "+str(index))
                        self.drop_widgets[index]=target
                        target.connect("clicked",lambda _,n=index:self.launch(workspace_command(n)))
                        drop_row.pack_start(target,True,True,0)
                app_menu.add(app_content);app_content.show_all()
                self.app_rendered=None
                self.render_apps()
                self.trace_lazy("apps")
            else:self.render_apps()
            GLib.timeout_add(250,self.trace_layout)
        def build_quick(self,menu):
            if not self.quick_built:
                ensure_compositor_idle()
                menu.remove(menu.get_child());self.populate_quick(menu)
            self.refresh_menu()
        def populate_quick(self,menu):
            self.quick_built=False
            column=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=4)
            column.set_border_width(7)
            scroll=Gtk.ScrolledWindow();scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
            scroll.set_min_content_width(230);scroll.set_max_content_height(430);scroll.set_propagate_natural_height(True)
            scroll.add(column);menu.add(scroll)
            self.telemetry_labels={}
            for key,label in (("network","Network"),("audio","Volume"),("microphone","Microphone"),
                              ("brightness","Brightness"),("bluetooth","Bluetooth"),("memory","Memory"),("cpu","CPU"),("temperature","CPU temperature"),("battery","Battery")):
                text=Gtk.Label(label=label+": Unavailable",xalign=0)
                text.get_style_context().add_class("muted");column.pack_start(text,False,False,0)
                self.telemetry_labels[key]=(label,text)
            self.control_buttons=[]
            for kind,steps in (("audio",(("−5",-5),("Mute","mute"),("+5",5))),("brightness",(("−5",-5),("+5",5)))):
                control=Gtk.Box(spacing=3);column.pack_start(control,False,False,0)
                control.pack_start(Gtk.Label(label="Volume" if kind=="audio" else "Brightness"),True,True,0)
                for label,step in steps:
                    b=Gtk.Button(label=label);b.set_sensitive(False);b.get_accessible().set_name(kind+" "+label)
                    b.connect("clicked",lambda _,k=kind,v=step:adjust(k if k!="audio" else "volume",v))
                    # audio telemetry is keyed by "audio", control kind by "volume"
                    self.control_buttons.append((kind,b));control.pack_start(b,False,False,0)
            self.mic_button=Gtk.Button(label="Toggle microphone mute");self.mic_button.set_sensitive(False)
            self.mic_button.connect("clicked",lambda _:service_action("mic-mute"));column.pack_start(self.mic_button,False,False,0)
            self.control_status=Gtk.Label(xalign=0);column.pack_start(self.control_status,False,False,0)
            self.media_label=Gtk.Label(label="Media unavailable",xalign=0);self.media_label.set_line_wrap(True)
            self.media_label.set_max_width_chars(28);column.pack_start(self.media_label,False,False,0)
            media_row=Gtk.Box(spacing=3);column.pack_start(media_row,False,False,0);self.media_buttons=[]
            for label,action in (("Previous","previous"),("Play/Pause","play-pause"),("Next","next")):
                b=Gtk.Button(label=label);b.set_sensitive(False);b.connect("clicked",lambda _,a=action:service_action(a))
                media_row.pack_start(b,True,True,0);self.media_buttons.append(b)
            self.privacy_label=Gtk.Label(label="Capture status unavailable",xalign=0);self.privacy_label.set_line_wrap(True)
            self.privacy_label.set_max_width_chars(28);column.pack_start(self.privacy_label,False,False,0)
            self.disk_label=Gtk.Label(label="Root disk unavailable",xalign=0);self.disk_label.set_line_wrap(True)
            self.disk_label.set_max_width_chars(28);column.pack_start(self.disk_label,False,False,0)
            self.power_label=Gtk.Label(label="Power profile unavailable",xalign=0);column.pack_start(self.power_label,False,False,0)
            profiles=Gtk.Box(spacing=3);column.pack_start(profiles,False,False,0);self.profile_buttons={}
            for name,label in (("power-saver","Saver"),("balanced","Balanced"),("performance","Fast")):
                b=Gtk.Button(label=label);b.set_sensitive(False);b.get_accessible().set_name(name)
                b.connect("clicked",lambda _,n=name:service_action("power",n));profiles.pack_start(b,True,True,0);self.profile_buttons[name]=b
            self.idle_button=Gtk.Button(label="Prevent system idle");self.idle_button.set_sensitive(idle is not None)
            self.idle_button.set_tooltip_text("Logind idle inhibition only, not compositor screen blanking or manual suspend")
            self.idle_button.connect("clicked",lambda _:idle.toggle() if idle else None)
            column.pack_start(self.idle_button,False,False,0);self.update_idle()
            self.compositor_button=Gtk.Button(label="Prevent display idle")
            self.compositor_button.set_tooltip_text("Wayland idle inhibition while native panels are visible; does not block manual suspend")
            self.compositor_button.connect("clicked",lambda _:compositor_idle.toggle([p.win for p in panels.values()]) if compositor_idle else None)
            column.pack_start(self.compositor_button,False,False,0);self.update_compositor_idle()
            self.dnd=Gtk.Button(label="DND unavailable");self.dnd.set_sensitive(False)
            self.dnd.connect("clicked",lambda _:service_action("dnd",not service_data.get("paused")));column.pack_start(self.dnd,False,False,0)
            self.notice_list=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=3);column.pack_start(self.notice_list,False,False,0)
            self.tray_label=Gtk.Label(label="Tray",xalign=0);column.pack_start(self.tray_label,False,False,0)
            self.tray_list=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=3)
            tray_scroll=Gtk.ScrolledWindow();tray_scroll.set_min_content_height(32);tray_scroll.set_max_content_height(120)
            tray_scroll.set_propagate_natural_height(True);tray_scroll.add(self.tray_list)
            column.pack_start(tray_scroll,False,False,0)
            def refresh_menu(*_):
                cache.invalidate("audio","brightness","media","power","notices")
                collect(full=True);collect_services(force=True)
            self.refresh_menu=refresh_menu
            for label,key in (("Terminal","terminal"),("Files","files"),("Browser","browser"),
                              ("Clipboard history","clipboard"),("Save area screenshot","capture"),("Security review","shield"),
                              ("Next wallpaper","wallpaper"),("System monitor","monitor"),("Root disk details","disk"),
                              ("Bluetooth settings","bluetooth"),("Audio","audio"),("Themes","theme"),("Sidebar","sidebar"),("Network","network"),
                              ("Notifications","notifications"),("Settings","settings"),("Lock","lock"),("Power menu","power")):
                b=self.button(column,label,key);b.connect("clicked",lambda *_:menu.popdown())
            row=Gtk.Box(spacing=3);column.pack_start(row,False,False,0)
            for i in range(6,11):
                b=Gtk.Button(label=str(i));b.set_tooltip_text("Workspace "+str(i));b.get_accessible().set_name("Workspace "+str(i))
                b.connect("clicked",lambda _,n=i:(self.launch(workspace_command(n)),menu.popdown()))
                row.pack_start(b,True,True,0);self.workspaces[i]=b
            if native:
                self.button(column,"Keep native after login","persist")
            close=Gtk.Button(label="Return to Waybar" if native else "Close preview")
            close.connect("clicked",lambda *_:Gtk.main_quit());column.pack_start(close,False,False,0)
            scroll.show_all()
            self.quick_built=True
            self.telemetry_state=None;self.services_state=None;self.privacy_state=object();self.tray_rows=None
            self.update_telemetry(latest);self.update_services(service_data);self.update_privacy(capture_state);self.update_tray()
            self.update_idle();self.update_compositor_idle()
            if self.workspace_state:
                name,active,occupied=self.workspace_state
                self.workspace_state=None;self.update(name,active,occupied,self.app_rows or [])
            self.trace_lazy("quick")
            GLib.timeout_add(250,self.trace_layout)
        def trace_layout(self):
            if self.closed or os.environ.get("GHOST_NATIVE_TRACE")!="1":return False
            def rect(widget):
                if not widget.get_mapped():return None
                pos=widget.translate_coordinates(self.win,0,0)
                if pos is None:return None
                a=widget.get_allocation()
                return [*pos,a.width,a.height]
            print("GHOST_NATIVE_LAYOUT "+json.dumps({"apps":rect(self.apps),"quick":rect(self.quick),"clock":rect(self.clock),"quick_open":self.quick_menu.get_mapped(),"menu":self.app_menu.get_mapped(),
                "drag":[rect(w) for w in self.drag_widgets],"drop":{str(k):rect(v) for k,v in self.drop_widgets.items()}}),flush=True)
            return False
        def button(self,parent,label,key,tooltip=None):
            b=Gtk.Button(label=label)
            if tooltip:b.set_tooltip_text(tooltip);b.get_accessible().set_name(tooltip)
            b.connect("clicked",lambda *_:self.launch(ACTIONS[key]));parent.pack_start(b,False,False,0);return b
        def launch(self,argv):
            try:
                pid,*_=GLib.spawn_async(list(argv),flags=GLib.SpawnFlags.SEARCH_PATH|GLib.SpawnFlags.DO_NOT_REAP_CHILD)
                GLib.child_watch_add(pid,lambda p,status:GLib.spawn_close_pid(p))
            except GLib.Error:pass
        def refresh_theme(self):
            nonlocal style_data
            t=tokens(CONFIG/"active-appearance.json")
            value=(stylesheet(t)+f"""
#ghost-native-panel {{ background:alpha({t['background']},.96);border:1px solid alpha({t['accent']},.45);border-radius:12px; }}
#ghost-native-panel button {{ padding:4px 5px; min-height:22px; min-width:14px; }}
#ghost-native-panel button.active {{ background:alpha({t['accent']},.22);border-color:{t['accent']}; }}
#ghost-native-panel button.occupied {{ border-bottom-color:{t['accent']}; }}
""").encode()
            if value!=style_data:self.css.load_from_data(value);style_data=value
        def theme_changed(self,monitor,file,other,event):
            if file.get_basename()=="active-appearance.json" or (other and other.get_basename()=="active-appearance.json"):self.refresh_theme()
        def tick(self):
            if self.closed:return False
            label=datetime.datetime.now().strftime("%H:%M")
            if self.clock.get_label()!=label:self.clock.set_label(label)

            # Fallback refresh when compositor event socket is unavailable.
            if not feed.sock:feed.connect();feed.request()
            return True
        def update_telemetry(self,data):
            if self.closed or data==self.telemetry_state:return
            self.telemetry_state=dict(data)
            self.battery.set_label(data.get("battery_label","Power"))
            self.battery.set_tooltip_text(data.get("battery","Unavailable"))
            if self.quick_built:
                self.mic_button.set_sensitive(percentage(data.get("microphone")) is not None)
                for key,b in self.control_buttons:b.set_sensitive(percentage(data.get(key)) is not None)
                for key,(label,widget) in self.telemetry_labels.items():
                    widget.set_text(label+": "+data.get(key,"Unavailable"))
            if os.environ.get("GHOST_NATIVE_TRACE")=="1":
                print("GHOST_NATIVE_TELEMETRY "+json.dumps(data,sort_keys=True),flush=True)
        def update_idle(self):
            if not idle or not self.quick_built:return
            self.idle_button.set_sensitive(not idle.pending)
            self.idle_button.set_label("Release idle inhibitor" if idle.fd is not None else "Idle request pending" if idle.pending else "Idle unavailable; retry" if idle.error else "Prevent system idle")
        def update_compositor_idle(self):
            if not self.quick_built:return
            self.compositor_button.set_sensitive(bool(compositor_idle and compositor_idle.available))
            self.compositor_button.set_label("Release display idle inhibitor" if compositor_idle and compositor_idle.enabled else "Prevent display idle")
        def update_privacy(self,privacy):
            if self.closed or privacy==self.privacy_state:return
            self.privacy_state=privacy
            active=[] if privacy is None else [label for key,label in (("audio","Audio capture"),("video","Video capture")) if privacy.get(key)]
            self.quick.set_label("AV" if len(active)==2 else "Mic" if "Audio capture" in active else "Video" if active else "Menu")
            self.quick.set_tooltip_text(", ".join(active) if active else "Quick settings and desktop controls")
            if self.quick_built:
                self.privacy_label.set_text("PipeWire capture status unavailable" if privacy is None else ", ".join(active) or "No matching PipeWire capture links")
                if privacy and privacy.get("incomplete"):self.privacy_label.set_text(", ".join(active)+" (partial graph)")
                self.privacy_label.set_tooltip_text("PipeWire graph only; not proof that all microphones or cameras are inactive")
        def update_services(self,data):
            if self.closed or data==self.services_state:return
            self.services_state=dict(data)
            media=data.get("media",{});status=media.get("status","Unavailable")
            privacy=capture_state;rows=data.get("notices")
            self.update_privacy(privacy)
            if self.quick_built:
                self.media_label.set_text(status+(" · "+media.get("title","") if media.get("title") else ""))
                self.media_label.set_tooltip_text(media.get("artist",""))
                for b in self.media_buttons:b.set_sensitive(bool(media.get("player")))
                self.disk_label.set_text("Root disk: "+data.get("disk","Unavailable"))
                self.power_label.set_text("Power: "+(data.get("power") or "Unavailable"))
                for name,b in self.profile_buttons.items():
                    b.set_sensitive(name in data.get("profiles",[]))
                    context=b.get_style_context()
                    (context.add_class if name==data.get("power") else context.remove_class)("active")
                paused=data.get("paused");self.dnd.set_sensitive(paused is not None)
                self.dnd.set_label("DND unavailable" if paused is None else "DND: On" if paused else "DND: Off")
                if rows!=self.notice_rows:
                    self.notice_rows=rows
                    for child in self.notice_list.get_children():child.destroy()
                    for ident,app,summary in rows or []:
                        b=Gtk.Button(label=app+": "+summary[:35]);b.set_tooltip_text(summary)
                        b.connect("clicked",lambda _,i=ident:service_action("notification",i));self.notice_list.pack_start(b,False,False,0)
                    if not rows:self.notice_list.pack_start(Gtk.Label(label="No recent notifications" if rows==[] else "History unavailable"),False,False,0)
                    self.notice_list.show_all()
            if os.environ.get("GHOST_NATIVE_TRACE")=="1":
                print("GHOST_NATIVE_SERVICES "+json.dumps({"media":bool(media.get("player")),"privacy_available":privacy is not None,"profiles":len(data.get("profiles",[])),"notices":None if rows is None else len(rows)}),flush=True)
        def update_tray(self):
            if self.closed:return
            visible=[] if not tray or not tray.owned else [(key,item) for key,item in sorted(tray.items.items()) if item["status"]!="Passive"]
            fingerprint=(bool(tray and tray.owned),tuple((key,item["title"],item["icon"],item["status"],item.get("pixmap"),item.get("menu"),item.get("menu_only")) for key,item in visible))
            if self.tray_rows==fingerprint:return
            self.tray_rows=fingerprint
            if self.quick_built:
                for child in self.tray_list.get_children():child.destroy()
                self.tray_label.set_text("Tray ("+str(len(visible))+")" if tray and tray.owned else "Tray unavailable (another watcher or preview)")
                for key,item in visible:
                    row=Gtk.Box(spacing=3);button=Gtk.Button(label=item["title"])
                    if item["icon"] and Gtk.IconTheme.get_default().has_icon(item["icon"]):
                        button.set_image(Gtk.Image.new_from_icon_name(item["icon"],Gtk.IconSize.MENU));button.set_always_show_image(True)
                    elif item.get("pixmap"):
                        width,height,rgba=item["pixmap"]
                        pix=GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(rgba),GdkPixbuf.Colorspace.RGB,True,8,width,height,width*4)
                        ratio=min(24/width,24/height,1)
                        pix=pix.scale_simple(max(1,round(width*ratio)),max(1,round(height*ratio)),GdkPixbuf.InterpType.BILINEAR)
                        button.set_image(Gtk.Image.new_from_pixbuf(pix));button.set_always_show_image(True)
                    def open_menu(widget,k=key):
                        current=tray.items.get(k)
                        if not current:return
                        if current.get("menu"):
                            try:
                                gi.require_version("DbusmenuGtk3","0.4")
                                from gi.repository import DbusmenuGtk3
                                menu=DbusmenuGtk3.Menu.new(current["owner"],current["menu"])
                                # Hold the GTK menu until it is dismissed.
                                self.open_tray_menu=menu
                                menu.connect("deactivate",lambda *_:setattr(self,"open_tray_menu",None))
                                menu.show();menu.popup_at_widget(widget,Gdk.Gravity.NORTH_WEST,Gdk.Gravity.SOUTH_WEST,None)
                                return
                            except (ValueError,ImportError,GLib.Error):pass
                        tray.activate(k,True)
                    if item.get("menu_only"):button.connect("clicked",open_menu)
                    else:button.connect("clicked",lambda _,k=key:tray.activate(k))
                    context=Gtk.Button(label="Menu");context.connect("clicked",open_menu)
                    row.pack_start(button,True,True,0);row.pack_start(context,False,False,0);self.tray_list.pack_start(row,False,False,0)
                self.tray_list.show_all()
            if os.environ.get("GHOST_NATIVE_TRACE")=="1":
                print("GHOST_NATIVE_TRAY "+json.dumps({"owned":bool(tray and tray.owned),"count":len(visible)}),flush=True)
        def refresh_workspaces(self):
            if not self.closed:feed.request()
        def update(self,name,active,occupied,apps):
            self.pending=False
            if self.closed:return False
            state=(name,active,frozenset(occupied))
            if self.workspace_state!=state:
                self.workspace_state=state
                for i,b in self.workspaces.items():
                    context=b.get_style_context()
                    for css_class,enabled in (("active",i==active),("occupied",i in occupied)):
                        (context.add_class if enabled else context.remove_class)(css_class)
            if self.app_rows!=apps:
                self.app_rows=apps
                self.apps.set_label("Win"+(f" {len(apps)}" if apps else ""))
            if self.app_list is not None and self.app_menu.get_mapped():self.render_apps()
            if os.environ.get("GHOST_NATIVE_TRACE")=="1":GLib.timeout_add(250,self.trace_layout)
            if os.environ.get("GHOST_NATIVE_TRACE")=="1":
                print("GHOST_NATIVE_APPS "+json.dumps({"monitor":name,"count":len(apps)}),flush=True)
                print("GHOST_NATIVE_WORKSPACE "+json.dumps({"monitor":name,"active":active,"occupied":sorted(occupied)}),flush=True)
            if self.dirty:self.dirty=False;self.refresh_workspaces()
            return False
        def render_apps(self):
            apps=self.app_rows or []
            if self.app_list is None or self.app_rendered==apps:return
            self.app_rendered=apps;self.drag_widgets=[]
            for child in self.app_list.get_children():child.destroy()
            for address,title in apps:
                b=Gtk.Button(label=title);b.set_tooltip_text(title)
                b.connect("clicked",lambda _,a=address:self.launch(focus_window(a)))
                self.drag_widgets.append(b)
                gesture=Gtk.GestureDrag.new(b);gesture.set_button(1)
                gesture.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
                b.ghost_drag=gesture
                drag={"active":False,"origin":None,"target":None}
                def begin(g,x,y,source=b,state=drag):
                    state.update(active=False,origin=source.translate_coordinates(self.win,int(x),int(y)),target=None)
                def update_drag(g,dx,dy,state=drag):
                    origin=state["origin"]
                    if origin is None:return
                    if not state["active"]:
                        if abs(dx)+abs(dy)<10:return
                        state["active"]=True;g.set_state(Gtk.EventSequenceState.CLAIMED)
                    x,y=origin[0]+dx,origin[1]+dy;state["target"]=None
                    for n,target in self.drop_widgets.items():
                        pos=target.translate_coordinates(self.win,0,0)
                        a=target.get_allocation()
                        hit=pos is not None and pos[0]<=x<pos[0]+a.width and pos[1]<=y<pos[1]+a.height
                        (target.get_style_context().add_class if hit else target.get_style_context().remove_class)("active")
                        if hit:state["target"]=n
                def end_drag(g,dx,dy,state=drag,a=address,update=update_drag):
                    if state["active"]:
                        update(g,dx,dy)
                        if state["target"] and a in {addr for addr,_ in self.app_rows or []}:
                            self.launch(move_window(a,state["target"]))
                    for target in self.drop_widgets.values():target.get_style_context().remove_class("active")
                    state.update(active=False,origin=None,target=None)
                gesture.connect("drag-begin",begin);gesture.connect("drag-update",update_drag);gesture.connect("drag-end",end_drag)
                row=Gtk.Box(spacing=3);row.pack_start(b,True,True,0)
                move=Gtk.ComboBoxText();move.append("","Move to…")
                for index in range(1,11):move.append(str(index),str(index))
                move.set_active(0);move.get_accessible().set_name("Move window to workspace")
                def selected(widget,a=address):
                    target=widget.get_active_id()
                    if target:
                        self.launch(move_window(a,int(target)));widget.set_active(0)
                move.connect("changed",selected);row.pack_start(move,False,False,0)
                self.app_list.pack_start(row,False,False,0)
            if not apps:self.app_list.pack_start(Gtk.Label(label="No windows on this output"),False,False,0)
            self.app_list.show_all()
            GLib.timeout_add(250,self.trace_layout)
        def cleanup(self,*_):
            if self.closed:return
            self.closed=True
            if compositor_idle:compositor_idle.remove(self.win)
            if self.tick_source:GLib.source_remove(self.tick_source);self.tick_source=0

    display=Gdk.Display.get_default()
    def add(_display,monitor):
        if monitor not in panels:
            panels[monitor]=Panel(monitor);panels[monitor].update_telemetry(latest);panels[monitor].update_services(service_data);panels[monitor].update_tray();collect();collect_services();feed.request()
    def remove(_display,monitor):
        panel=panels.pop(monitor,None)
        if panel:panel.win.destroy()
    for i in range(display.get_n_monitors()):add(display,display.get_monitor(i))
    if not panels:return 2
    display.connect("monitor-added",add);display.connect("monitor-removed",remove)
    theme_monitor=Gio.File.new_for_path(str(CONFIG)).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES,None)
    def theme_changed(m,f,o,e):
        if f.get_basename()=="active-appearance.json" or (o and o.get_basename()=="active-appearance.json"):
            for panel in list(panels.values()):
                panel.refresh_theme();break
    theme_monitor.connect("changed",theme_changed)
    def reconcile():
        feed.connect();feed.request();return True
    workspace_timer=GLib.timeout_add_seconds(60,reconcile)
    import time
    detector=ResumeDetector(time.clock_gettime(time.CLOCK_BOOTTIME)-time.monotonic())
    def wake():
        nonlocal reset_pending
        reset_pending=True
        cache.invalidate("audio","brightness","network","bluetooth","media","power","notices")
        if os.environ.get("GHOST_NATIVE_TRACE")=="1":print("GHOST_NATIVE_RESUME",flush=True)
        if tray:tray.refresh()
        collect_services()
        for panel in list(panels.values()):
            panel.refresh_workspaces();panel.refresh_theme()
        feed.connect()
        collect()
    def resume_tick():
        now=time.clock_gettime(time.CLOCK_BOOTTIME)-time.monotonic()
        if detector.update(now):wake()
        return True
    def sleep_signal(connection,sender,path,interface,signal,parameters):
        if parameters.unpack()==(False,):wake()
    bus=None;subscription=0
    try:
        bus=Gio.bus_get_sync(Gio.BusType.SYSTEM,None)
        subscription=bus.signal_subscribe("org.freedesktop.login1","org.freedesktop.login1.Manager","PrepareForSleep",
            "/org/freedesktop/login1",None,Gio.DBusSignalFlags.NONE,sleep_signal)
    except GLib.Error:pass
    resume_timer=GLib.timeout_add_seconds(3,resume_tick)
    services_timer=GLib.timeout_add_seconds(30,collect_services)
    timer=GLib.timeout_add_seconds(15,collect)
    fallback_timer=GLib.timeout_add_seconds(60,lambda:collect(full=True))
    def terminate():
        Gtk.main_quit();return False
    term_source=GLib.unix_signal_add(GLib.PRIORITY_DEFAULT,signal.SIGTERM,terminate)
    try:Gtk.main()
    finally:
        if GLib.MainContext.default().find_source_by_id(term_source):GLib.source_remove(term_source)
        GLib.source_remove(timer);GLib.source_remove(fallback_timer);GLib.source_remove(resume_timer);GLib.source_remove(services_timer);GLib.source_remove(workspace_timer);events.close();feed.close();capture.close();theme_monitor.cancel()
        if bus and subscription:bus.signal_unsubscribe(subscription)
        if tray:tray.close()
        if idle:idle.close()
        if compositor_idle:compositor_idle.close()
        for panel in list(panels.values()):panel.win.destroy()
        Gtk.StyleContext.remove_provider_for_screen(Gdk.Screen.get_default(),css)
    return 0
if __name__=="__main__":raise SystemExit(run("--native" in sys.argv[1:]))
