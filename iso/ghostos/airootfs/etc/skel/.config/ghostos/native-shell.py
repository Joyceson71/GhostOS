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
from native_state import telemetry,workspace_snapshot,monitor_state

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
    panels={}
    polling=False
    def collect():
        nonlocal polling
        if polling:return True
        polling=True
        def worker():
            try:data=telemetry()
            except Exception:data={}
            GLib.idle_add(deliver,data)
        threading.Thread(target=worker,daemon=True).start()
        return True
    def deliver(data):
        nonlocal polling
        polling=False
        for panel in list(panels.values()):panel.update_telemetry(data)
        return False
    class Panel:
        def __init__(self,monitor):
            self.output=monitor;self.closed=False;self.pending=False;self.dirty=False;self.events=None;self.watch=0;self.tick_source=0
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
            self.button(left,"Win","windows","Running applications")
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
            column.set_border_width(7);menu.add(column);quick.set_popover(menu)
            self.telemetry_labels={}
            for key,label in (("network","Network"),("audio","Volume"),("microphone","Microphone"),
                              ("brightness","Brightness"),("bluetooth","Bluetooth"),("memory","Memory"),("battery","Battery")):
                text=Gtk.Label(label=label+": Unavailable",xalign=0)
                text.get_style_context().add_class("muted");column.pack_start(text,False,False,0)
                self.telemetry_labels[key]=(label,text)
            menu.connect("show",lambda *_:collect())
            for label,key in (("Audio","audio"),("Themes","theme"),("Sidebar","sidebar"),("Network","network"),
                              ("Notifications","notifications"),("Settings","settings"),("Lock","lock"),("Power menu","power")):
                b=self.button(column,label,key);b.connect("clicked",lambda *_:menu.popdown())
            row=Gtk.Box(spacing=3);column.pack_start(row,False,False,0)
            for i in range(6,11):
                b=Gtk.Button(label=str(i));b.set_tooltip_text("Workspace "+str(i))
                b.connect("clicked",lambda _,n=i:(self.launch(workspace_command(n)),menu.popdown()))
                row.pack_start(b,True,True,0);self.workspaces[i]=b
            close=Gtk.Button(label="Return to Waybar" if native else "Close preview")
            close.connect("clicked",lambda *_:Gtk.main_quit());column.pack_start(close,False,False,0)
            right.pack_start(quick,False,False,0)
            column.show_all();calendar.get_child().show_all()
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
            if not self.events:self.refresh_workspaces()
            return True
        def update_telemetry(self,data):
            if self.closed:return
            self.battery.set_label(data.get("battery_label","Power"))
            self.battery.set_tooltip_text(data.get("battery","Unavailable"))
            for key,(label,widget) in self.telemetry_labels.items():
                widget.set_text(label+": "+data.get(key,"Unavailable"))
            if os.environ.get("GHOST_NATIVE_TRACE")=="1":
                print("GHOST_NATIVE_TELEMETRY "+json.dumps(data,sort_keys=True),flush=True)
        def refresh_workspaces(self):
            if self.closed:return
            if self.pending:self.dirty=True;return
            self.pending=True
            g=self.output.get_geometry();geometry=(g.x,g.y,g.width,g.height)
            def work():GLib.idle_add(self.update,*monitor_state(geometry,*workspace_snapshot()))
            threading.Thread(target=work,daemon=True).start()
        def update(self,name,active,occupied):
            self.pending=False
            if self.closed:return False
            for i,b in self.workspaces.items():
                context=b.get_style_context()
                for css_class,enabled in (("active",i==active),("occupied",i in occupied)):
                    (context.add_class if enabled else context.remove_class)(css_class)
            if os.environ.get("GHOST_NATIVE_TRACE")=="1":
                print("GHOST_NATIVE_WORKSPACE "+json.dumps({"monitor":name,"active":active,"occupied":sorted(occupied)}),flush=True)
            if self.dirty:self.dirty=False;self.refresh_workspaces()
            return False
        def connect_events(self):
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
            if any(key in data for key in (b"workspace",b"openwindow",b"closewindow",b"movewindow",b"focusedmon")):self.refresh_workspaces()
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
    timer=GLib.timeout_add_seconds(10,collect)
    try:Gtk.main()
    finally:
        GLib.source_remove(timer)
        for panel in list(panels.values()):panel.win.destroy()
    return 0
if __name__=="__main__":raise SystemExit(run("--native" in sys.argv[1:]))
