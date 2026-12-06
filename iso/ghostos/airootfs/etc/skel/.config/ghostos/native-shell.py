#!/usr/bin/env python3
"""Native GhostOS panel preview. No replacement of the active session bar."""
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

CONFIG=Path(os.environ.get("XDG_CONFIG_HOME") or Path.home()/".config")/"ghostos"
ACTIONS={
    "applications":("ghost-command","--overview"),
    "settings":("ghost-command","--center"),
    "notifications":("ghost-command","--notifications"),
    "network":("ghost-command","--network"),
    "battery":("ghost-command","--battery"),
    "lock":("hyprlock",),
    "power":("ghost-power",),
}
def workspace_command(index):
    if type(index) is not int or not 1<=index<=10:raise ValueError("Invalid workspace")
    return ["hyprctl","dispatch",f'hl.dsp.focus({{ workspace = "{index}" }})']

def workspace_state():
    try:
        active=json.loads(subprocess.check_output(["hyprctl","-j","activeworkspace"],timeout=2,text=True))
        rows=json.loads(subprocess.check_output(["hyprctl","-j","workspaces"],timeout=2,text=True))
        ident=active.get("id")
        return ident if type(ident) is int else None,{r["id"] for r in rows if type(r.get("id")) is int and r.get("windows",0)>0}
    except (OSError,ValueError,TypeError,AttributeError,KeyError,subprocess.SubprocessError):return None,set()

def battery_text(root=Path("/sys/class/power_supply")):
    for path in sorted(root.glob("*")):
        try:
            if (path/"type").read_text().strip()!="Battery":continue
            level=int((path/"capacity").read_text())
            if 0<=level<=100:return str(level)+"%"
        except (OSError,ValueError):continue
    return "Power"

def run():
    import gi
    gi.require_version("Gtk","3.0");gi.require_version("GtkLayerShell","0.1")
    from gi.repository import Gtk,Gdk,Gio,GLib,GtkLayerShell as Layer
    if not Layer.is_supported():return 2
    class Panel:
        def __init__(self):
            self.closed=False;self.pending=False;self.dirty=False;self.events=None;self.watch=0
            self.css=Gtk.CssProvider()
            Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(),self.css,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            self.win=Gtk.Window();self.win.set_name("ghost-native-panel");self.win.set_decorated(False)
            self.win.set_resizable(False);self.win.set_accept_focus(False)
            Layer.init_for_window(self.win);Layer.set_namespace(self.win,"ghost-native-preview")
            Layer.set_layer(self.win,Layer.Layer.OVERLAY)
            for edge in (Layer.Edge.BOTTOM,Layer.Edge.LEFT,Layer.Edge.RIGHT):Layer.set_anchor(self.win,edge,True)
            Layer.set_margin(self.win,Layer.Edge.BOTTOM,8);Layer.set_margin(self.win,Layer.Edge.LEFT,12);Layer.set_margin(self.win,Layer.Edge.RIGHT,12)
            Layer.set_exclusive_zone(self.win,0);Layer.set_keyboard_mode(self.win,Layer.KeyboardMode.NONE)
            self.win.connect("destroy",self.quit)
            root=Gtk.Box(spacing=8);root.set_border_width(7);self.win.add(root)
            left=Gtk.Box(spacing=5);middle=Gtk.Box(spacing=5);right=Gtk.Box(spacing=5)
            root.pack_start(left,False,False,0);root.set_center_widget(middle);root.pack_end(right,False,False,0)
            self.button(left,"Applications","applications")
            self.workspaces={}
            for i in range(1,6):
                b=Gtk.Button(label=str(i));b.connect("clicked",lambda _,n=i:self.launch(workspace_command(n)))
                left.pack_start(b,False,False,0);self.workspaces[i]=b
            self.clock=Gtk.Label();middle.pack_start(self.clock,False,False,0)
            for label,key in (("Network","network"),("Notifications","notifications"),("Settings","settings"),("Lock","lock"),("Power","power")):
                self.button(right,label,key)
            self.battery=self.button(right,"Battery","battery")
            close=Gtk.Button(label="Close preview");close.connect("clicked",lambda *_:self.win.destroy());right.pack_end(close,False,False,0)
            self.refresh_theme()
            self.monitor=Gio.File.new_for_path(str(CONFIG)).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES,None)
            self.monitor.connect("changed",self.theme_changed)
            self.win.show_all();self.tick();self.refresh_workspaces()
            GLib.timeout_add_seconds(15,self.tick)
            self.connect_events()
        def button(self,parent,label,key):
            b=Gtk.Button(label=label);b.connect("clicked",lambda *_:self.launch(ACTIONS[key]));parent.pack_start(b,False,False,0);return b
        def launch(self,argv):
            try:
                pid,*_=GLib.spawn_async(list(argv),flags=GLib.SpawnFlags.SEARCH_PATH|GLib.SpawnFlags.DO_NOT_REAP_CHILD)
                GLib.child_watch_add(pid,lambda p,status:GLib.spawn_close_pid(p))
            except GLib.Error:pass
        def refresh_theme(self):
            t=tokens(CONFIG/"active-appearance.json")
            self.css.load_from_data((stylesheet(t)+f"""
#ghost-native-panel {{ background:alpha({t['background']},.96);border:1px solid alpha({t['accent']},.45);border-radius:12px; }}
#ghost-native-panel button {{ padding:6px 9px; }}
#ghost-native-panel button.active {{ background:alpha({t['accent']},.22);border-color:{t['accent']}; }}
#ghost-native-panel button.occupied {{ border-bottom-color:{t['accent']}; }}
""").encode())
        def theme_changed(self,monitor,file,other,event):
            if file.get_basename()=="active-appearance.json" or (other and other.get_basename()=="active-appearance.json"):self.refresh_theme()
        def tick(self):
            if self.closed:return False
            self.clock.set_text(datetime.datetime.now().strftime("%a %d %b  ·  %H:%M"))
            self.battery.set_label(battery_text())
            # Fallback refresh when compositor event socket is unavailable.
            if not self.events:self.refresh_workspaces()
            return True
        def refresh_workspaces(self):
            if self.closed:return
            if self.pending:self.dirty=True;return
            self.pending=True
            def work():GLib.idle_add(self.update,*workspace_state())
            threading.Thread(target=work,daemon=True).start()
        def update(self,active,occupied):
            self.pending=False
            if self.closed:return False
            for i,b in self.workspaces.items():
                context=b.get_style_context()
                for name,enabled in (("active",i==active),("occupied",i in occupied)):
                    (context.add_class if enabled else context.remove_class)(name)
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
        def quit(self,*_):
            self.closed=True
            if self.watch:GLib.source_remove(self.watch)
            if self.events:self.events.close()
            Gtk.main_quit()
    panel=Panel()
    Gtk.main()
    return 0
if __name__=="__main__":raise SystemExit(run())
