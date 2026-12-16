#!/usr/bin/env python3
"""Native GhostOS panel preview and explicit experimental session trial."""
import datetime
import json
import os
from pathlib import Path
import socket
import subprocess
import threading
import re
import sys
sys.dont_write_bytecode=True
from design import tokens,stylesheet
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
}
def workspace_command(index):
    if type(index) is not int or not 1<=index<=10:raise ValueError("Invalid workspace")
    return ["hyprctl","dispatch",f'hl.dsp.focus({{ workspace = "{index}" }})']

def run(native=False):
    import gi
    gi.require_version("Gtk","3.0");gi.require_version("GtkLayerShell","0.1")
    from gi.repository import Gtk,Gdk,Gio,GLib,GtkLayerShell as Layer
    if not Layer.is_supported():return 2
    # One bounded asynchronous telemetry poll for all outputs; GTK never waits for commands.
    panels={};tray=None
    def tray_changed():
        for panel in list(panels.values()):panel.update_tray()
    if native:
        try:
            from native_tray import Tray
            tray=Tray(tray_changed)
        except GLib.Error:pass
    polling=False;changing=False;sampler=Sampler();latest={};reset_pending=False
    def collect():
        nonlocal polling,reset_pending
        if polling or changing:return True
        if reset_pending:sampler.reset();reset_pending=False
        polling=True
        def worker():
            try:data=sampler.sample()
            except Exception:data={}
            GLib.idle_add(deliver,data)
        threading.Thread(target=worker,daemon=True).start()
        return True
    def deliver(data):
        nonlocal polling
        polling=False
        if reset_pending:collect();return False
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
        for panel in list(panels.values()):panel.control_status.set_text("Applying…")
        def work():
            ok=apply_control(action,value)
            GLib.idle_add(finished,ok)
        def finished(ok):
            nonlocal changing
            changing=False
            for panel in list(panels.values()):panel.control_status.set_text("" if ok else "Control unavailable")
            collect()
            return False
        threading.Thread(target=work,daemon=True).start()
    class Panel:
        def __init__(self,monitor):
            self.app_rows=None;self.tray_rows=None;self.output=monitor;self.closed=False;self.pending=False;self.dirty=False;self.events=None;self.watch=0;self.tick_source=0
            self.css=Gtk.CssProvider()
            Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(),self.css,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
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
            # Compact controls fit narrow outputs; less-used actions are in a popover.
            root=Gtk.Box(spacing=4);root.set_border_width(4);self.win.add(root)
            left=Gtk.Box(spacing=3);middle=Gtk.Box(spacing=3);right=Gtk.Box(spacing=3)
            root.pack_start(left,False,False,0);root.set_center_widget(middle);root.pack_end(right,False,False,0)
            self.button(left,"Apps","applications","Application launcher")
            self.apps=Gtk.MenuButton(label="Win");self.apps.set_tooltip_text("Running applications")
            app_menu=Gtk.Popover.new(self.apps);self.app_list=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=3)
            app_scroll=Gtk.ScrolledWindow();app_scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
            app_scroll.set_min_content_width(220);app_scroll.set_max_content_height(280);app_scroll.set_propagate_natural_height(True)
            app_scroll.add(self.app_list);app_menu.add(app_scroll);self.apps.set_popover(app_menu)
            left.pack_start(self.apps,False,False,0);app_scroll.show_all()
            self.workspaces={}
            for i in range(1,6):
                b=Gtk.Button(label=str(i));b.set_tooltip_text("Workspace "+str(i))
                b.connect("clicked",lambda _,n=i:self.launch(workspace_command(n)))
                left.pack_start(b,False,False,0);self.workspaces[i]=b
            self.clock=Gtk.MenuButton();self.clock.set_tooltip_text("Calendar")
            calendar=Gtk.Popover.new(self.clock);calendar.add(Gtk.Calendar())
            self.clock.set_popover(calendar);middle.pack_start(self.clock,False,False,0)
            self.battery=self.button(right,"Power","battery","Battery and charging")
            quick=Gtk.MenuButton(label="Menu");quick.set_tooltip_text("Quick settings and desktop controls")
            menu=Gtk.Popover.new(quick);column=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=4)
            column.set_border_width(7)
            scroll=Gtk.ScrolledWindow();scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
            scroll.set_min_content_width(230);scroll.set_max_content_height(430);scroll.set_propagate_natural_height(True)
            scroll.add(column);menu.add(scroll);quick.set_popover(menu)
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
                    b=Gtk.Button(label=label);b.set_sensitive(False)
                    b.connect("clicked",lambda _,k=kind,v=step:adjust(k if k!="audio" else "volume",v))
                    # audio telemetry is keyed by "audio", control kind by "volume"
                    self.control_buttons.append((kind,b));control.pack_start(b,False,False,0)
            self.control_status=Gtk.Label(xalign=0);column.pack_start(self.control_status,False,False,0)
            self.tray_label=Gtk.Label(label="Tray",xalign=0);column.pack_start(self.tray_label,False,False,0)
            self.tray_list=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=3)
            tray_scroll=Gtk.ScrolledWindow();tray_scroll.set_min_content_height(32);tray_scroll.set_max_content_height(120)
            tray_scroll.set_propagate_natural_height(True);tray_scroll.add(self.tray_list)
            column.pack_start(tray_scroll,False,False,0)
            self.update_tray()
            menu.connect("show",lambda *_:collect())
            for label,key in (("Audio","audio"),("Themes","theme"),("Sidebar","sidebar"),("Network","network"),
                              ("Notifications","notifications"),("Settings","settings"),("Lock","lock"),("Power menu","power")):
                b=self.button(column,label,key);b.connect("clicked",lambda *_:menu.popdown())
            row=Gtk.Box(spacing=3);column.pack_start(row,False,False,0)
            for i in range(6,11):
                b=Gtk.Button(label=str(i));b.set_tooltip_text("Workspace "+str(i))
                b.connect("clicked",lambda _,n=i:(self.launch(workspace_command(n)),menu.popdown()))
                row.pack_start(b,True,True,0);self.workspaces[i]=b
            if native:
                self.button(column,"Keep native after login","persist")
            close=Gtk.Button(label="Return to Waybar" if native else "Close preview")
            close.connect("clicked",lambda *_:Gtk.main_quit());column.pack_start(close,False,False,0)
            right.pack_start(quick,False,False,0)
            scroll.show_all();calendar.get_child().show_all()
            self.refresh_theme()
            self.monitor=Gio.File.new_for_path(str(CONFIG)).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES,None)
            self.monitor.connect("changed",self.theme_changed)
            self.win.show_all();self.tick();self.refresh_workspaces()
            self.tick_source=GLib.timeout_add_seconds(15,self.tick)
            self.connect_events()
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
            t=tokens(CONFIG/"active-appearance.json")
            self.css.load_from_data((stylesheet(t)+f"""
#ghost-native-panel {{ background:alpha({t['background']},.96);border:1px solid alpha({t['accent']},.45);border-radius:12px; }}
#ghost-native-panel button {{ padding:4px 5px; min-height:22px; min-width:14px; }}
#ghost-native-panel button.active {{ background:alpha({t['accent']},.22);border-color:{t['accent']}; }}
#ghost-native-panel button.occupied {{ border-bottom-color:{t['accent']}; }}
""").encode())
        def theme_changed(self,monitor,file,other,event):
            if file.get_basename()=="active-appearance.json" or (other and other.get_basename()=="active-appearance.json"):self.refresh_theme()
        def tick(self):
            if self.closed:return False
            self.clock.set_label(datetime.datetime.now().strftime("%H:%M"))

            # Fallback refresh when compositor event socket is unavailable.
            if not self.events:self.connect_events()
            self.refresh_workspaces()
            return True
        def update_telemetry(self,data):
            if self.closed:return
            self.battery.set_label(data.get("battery_label","Power"))
            self.battery.set_tooltip_text(data.get("battery","Unavailable"))
            for key,b in self.control_buttons:b.set_sensitive(percentage(data.get(key)) is not None)
            for key,(label,widget) in self.telemetry_labels.items():
                widget.set_text(label+": "+data.get(key,"Unavailable"))
            if os.environ.get("GHOST_NATIVE_TRACE")=="1":
                print("GHOST_NATIVE_TELEMETRY "+json.dumps(data,sort_keys=True),flush=True)
        def update_tray(self):
            if self.closed:return
            visible=[] if not tray or not tray.owned else [(key,item) for key,item in sorted(tray.items.items()) if item["status"]!="Passive"]
            fingerprint=(bool(tray and tray.owned),tuple((key,item["title"],item["icon"],item["status"]) for key,item in visible))
            if self.tray_rows==fingerprint:return
            self.tray_rows=fingerprint
            for child in self.tray_list.get_children():child.destroy()
            self.tray_label.set_text("Tray ("+str(len(visible))+")" if tray and tray.owned else "Tray unavailable (another watcher or preview)")
            for key,item in visible:
                row=Gtk.Box(spacing=3);button=Gtk.Button(label=item["title"])
                if item["icon"] and Gtk.IconTheme.get_default().has_icon(item["icon"]):
                    button.set_image(Gtk.Image.new_from_icon_name(item["icon"],Gtk.IconSize.MENU));button.set_always_show_image(True)
                button.connect("clicked",lambda _,k=key:tray.activate(k))
                context=Gtk.Button(label="Menu");context.connect("clicked",lambda _,k=key:tray.activate(k,True))
                row.pack_start(button,True,True,0);row.pack_start(context,False,False,0);self.tray_list.pack_start(row,False,False,0)
            self.tray_list.show_all()
            if os.environ.get("GHOST_NATIVE_TRACE")=="1":
                print("GHOST_NATIVE_TRAY "+json.dumps({"owned":bool(tray and tray.owned),"count":len(visible)}),flush=True)
        def refresh_workspaces(self):
            if self.closed:return
            if self.pending:self.dirty=True;return
            self.pending=True
            g=self.output.get_geometry();geometry=(g.x,g.y,g.width,g.height)
            def work():
                monitors,spaces=workspace_snapshot();name,active,occupied=monitor_state(geometry,monitors,spaces)
                ident=next((m.get("id") for m in monitors if isinstance(m,dict) and m.get("name")==name),None)
                try:clients=json.loads(command("hyprctl","-j","clients"))
                except ValueError:clients=[]
                GLib.idle_add(self.update,name,active,occupied,running_apps(clients,ident))
            threading.Thread(target=work,daemon=True).start()
        def update(self,name,active,occupied,apps):
            self.pending=False
            if self.closed:return False
            for i,b in self.workspaces.items():
                context=b.get_style_context()
                for css_class,enabled in (("active",i==active),("occupied",i in occupied)):
                    (context.add_class if enabled else context.remove_class)(css_class)
            if self.app_rows!=apps:
                self.app_rows=apps
                self.apps.set_label("Win"+(f" {len(apps)}" if apps else ""))
                for child in self.app_list.get_children():child.destroy()
                for address,title in apps:
                    b=Gtk.Button(label=title);b.set_tooltip_text(title)
                    b.connect("clicked",lambda _,a=address:self.launch(focus_window(a)))
                    self.app_list.pack_start(b,False,False,0)
                if not apps:self.app_list.pack_start(Gtk.Label(label="No windows on this output"),False,False,0)
                self.app_list.show_all()
            if os.environ.get("GHOST_NATIVE_TRACE")=="1":
                print("GHOST_NATIVE_APPS "+json.dumps({"monitor":name,"count":len(apps)}),flush=True)
                print("GHOST_NATIVE_WORKSPACE "+json.dumps({"monitor":name,"active":active,"occupied":sorted(occupied)}),flush=True)
            if self.dirty:self.dirty=False;self.refresh_workspaces()
            return False
        def connect_events(self):
            if self.events:return
            signature=os.environ.get("HYPRLAND_INSTANCE_SIGNATURE","")
            if not re.fullmatch(r"[A-Za-z0-9_]+",signature):return
            try:
                sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);sock.settimeout(1)
                sock.connect(str(Path(os.environ["XDG_RUNTIME_DIR"])/"hypr"/signature/".socket2.sock"))
                sock.setblocking(False);self.events=sock
                self.watch=GLib.io_add_watch(sock.fileno(),GLib.PRIORITY_DEFAULT,GLib.IO_IN|GLib.IO_HUP|GLib.IO_ERR,self.event)
            except (OSError,KeyError):
                if 'sock' in locals():sock.close()
        def event(self,fd,condition):
            try:data=self.events.recv(8192)
            except BlockingIOError:return True
            except OSError:data=b""
            if not data or condition & (GLib.IO_HUP|GLib.IO_ERR):
                self.events.close();self.events=None;self.watch=0;return False
            if any(key in data for key in (b"workspace",b"openwindow",b"closewindow",b"movewindow",b"focusedmon",b"windowtitle")):self.refresh_workspaces()
            return True
        def cleanup(self,*_):
            if self.closed:return
            self.closed=True
            if self.tick_source:GLib.source_remove(self.tick_source);self.tick_source=0
            if self.watch:GLib.source_remove(self.watch);self.watch=0
            if self.events:self.events.close();self.events=None
            self.monitor.cancel()
            Gtk.StyleContext.remove_provider_for_screen(Gdk.Screen.get_default(),self.css)
    display=Gdk.Display.get_default()
    def add(_display,monitor):
        if monitor not in panels:
            panels[monitor]=Panel(monitor);collect()
    def remove(_display,monitor):
        panel=panels.pop(monitor,None)
        if panel:panel.win.destroy()
    for i in range(display.get_n_monitors()):add(display,display.get_monitor(i))
    if not panels:return 2
    display.connect("monitor-added",add);display.connect("monitor-removed",remove)
    import time
    detector=ResumeDetector(time.clock_gettime(time.CLOCK_BOOTTIME)-time.monotonic())
    def wake():
        nonlocal reset_pending
        reset_pending=True
        if os.environ.get("GHOST_NATIVE_TRACE")=="1":print("GHOST_NATIVE_RESUME",flush=True)
        if tray:tray.refresh()
        for panel in list(panels.values()):
            panel.connect_events();panel.refresh_workspaces();panel.refresh_theme()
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
    timer=GLib.timeout_add_seconds(10,collect)
    try:Gtk.main()
    finally:
        GLib.source_remove(timer);GLib.source_remove(resume_timer)
        if bus and subscription:bus.signal_unsubscribe(subscription)
        if tray:tray.close()
        for panel in list(panels.values()):panel.win.destroy()
    return 0
if __name__=="__main__":raise SystemExit(run("--native" in sys.argv[1:]))
