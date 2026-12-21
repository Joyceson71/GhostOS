#!/usr/bin/env python3
"""Event-driven, lightweight hover dock. No polling or persistent rendering."""
import fcntl
import json
import os
from pathlib import Path
import re
import socket
import sys

CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home()/".config")
DIR = CONFIG/"ghostos"
ACTIONS = [
    ("󰆍","Terminal",["kitty"]),("󰉋","Files",["dolphin"]),
    ("󰈹","Browser",["firefox"]),("󰀻","Applications",["ghost-command"]),
    ("󰔎","Themes",["ghost-theme","menu"]),("󰸉","Wallpapers",["ghost-wallpaper","menu"]),
    ("󰒓","Settings",["ghost-control"]),
]
DEFAULT = {'key': 'luna-drift', 'label': 'Luna Drift', 'layout': 'minimal', 'accent': '#C6B8FF', 'foreground': '#F0EDFF', 'background': '#0B1020', 'radius': 14}

def profile():
    result=DEFAULT.copy()
    try:
        data=json.loads((DIR/"active-appearance.json").read_text())
        for key in ("accent","foreground","background"):
            if re.fullmatch(r"#[a-fA-F0-9]{6}",str(data.get(key,""))):result[key]=data[key]
        if data.get("key") in ('luna-drift', 'faithful-witness', 'lesser-light', 'moonlit-refuge', 'night-of-praise', 'eternal-light'):
            result["key"]=data["key"]
        for key in ("label","layout"):
            if isinstance(data.get(key),str):result[key]=data[key][:80]
        result["radius"]=max(0,min(20,int(data.get("radius",3))))
    except (OSError,ValueError,TypeError,AttributeError):pass
    return result

def endpoint():
    runtime=Path(os.environ["XDG_RUNTIME_DIR"])
    display=re.sub(r"[^a-zA-Z0-9_-]","_",os.environ.get("WAYLAND_DISPLAY","wayland-0"))
    return runtime/("ghost-sidebar-"+display+".sock")

def request(action):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
        client.settimeout(1)
        client.connect(str(endpoint()))
        client.sendall(action.encode()+b"\n")
        client.shutdown(socket.SHUT_WR)
        print(client.recv(4096).decode().strip())

def run():
    import gi
    gi.require_version("Gtk","3.0")
    gi.require_version("GtkLayerShell","0.1")
    from gi.repository import Gtk,Gdk,Gio,GLib,GtkLayerShell as Layer
    if not Layer.is_supported():return 2
    path=endpoint()
    lock=open(str(path)+".lock","a")
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:return 0
    path.unlink(missing_ok=True)
    server=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
    server.bind(str(path));path.chmod(0o600);server.listen(4);server.setblocking(False)

    class Dock:
        def __init__(self):
            self.enabled=True;self.revealed=False;self.pinned=False;self.timer=0
            self.provider=Gtk.CssProvider()
            Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(),self.provider,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            self.edge=self.window("ghost-sidebar-trigger",7,344)
            trigger=Gtk.DrawingArea()
            trigger.set_size_request(7,344)
            self.edge.add(trigger)
            self.edge.connect("realize",self.shape_trigger)
            self.edge.connect("size-allocate",self.shape_trigger)
            self.edge.connect("enter-notify-event",self.enter)
            self.edge.connect("leave-notify-event",self.leave)
            self.panel=self.window("ghost-sidebar",72,344)
            self.panel.connect("enter-notify-event",self.enter)
            self.panel.connect("leave-notify-event",self.leave)
            self.panel.set_name("ghost-dock")
            column=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=5)
            column.set_border_width(9);self.panel.add(column)
            for icon,label,cmd in ACTIONS:
                button=Gtk.Button(label=icon);button.set_tooltip_text(label)
                button.set_size_request(50,40)
                button.connect("clicked",lambda _,argv=cmd:self.launch(argv))
                column.pack_start(button,False,False,0)
            self.refresh()
            # Monitor the directory, not the inode: the theme engine uses atomic rename.
            self.monitor=Gio.File.new_for_path(str(DIR)).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES,None)
            self.monitor.connect("changed",self.changed)
            self.edge.show_all()
        def window(self,name,w,h):
            win=Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
            win.set_name(name);win.set_decorated(False);win.set_resizable(False);win.set_accept_focus(False)
            win.set_default_size(w,h);win.set_size_request(w,h);win.resize(w,h)
            visual=win.get_screen().get_rgba_visual()
            if visual:win.set_visual(visual)
            Layer.init_for_window(win);Layer.set_namespace(win,name);Layer.set_layer(win,Layer.Layer.OVERLAY)
            Layer.set_anchor(win,Layer.Edge.LEFT,True);Layer.set_exclusive_zone(win,0)
            Layer.set_keyboard_mode(win,Layer.KeyboardMode.NONE)
            win.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK|Gdk.EventMask.LEAVE_NOTIFY_MASK)
            return win
        def shape_trigger(self,*_):
            # Some GTK versions impose a larger minimum toplevel size. Only
            # the seven-pixel strip may receive input even in that case.
            import cairo
            window=self.edge.get_window()
            if window:
                window.input_shape_combine_region(cairo.Region(cairo.RectangleInt(0,0,7,344)),0,0)
        def changed(self,monitor,file,other,event):
            if file.get_basename()=="active-appearance.json" or (other and other.get_basename()=="active-appearance.json"):
                self.refresh()
        def refresh(self):
            self.p=profile();p=self.p
            art=CONFIG/"waybar/reference-art"/(p["key"]+"-sidebar.png")
            background=f'background-image:url("{art.as_uri()}");background-size:100% 100%;' if art.is_file() else ""
            self.provider.load_from_data(f"""
            #ghost-sidebar-trigger {{ background: transparent; border-left: 2px solid alpha({p['accent']},0.45); }}
            #ghost-dock {{ background: alpha({p['background']},0.94); {background} border:1px solid {p['accent']}; border-radius:{p['radius']}px; }}
            #ghost-dock button {{ background:transparent;color:{p['foreground']};border:1px solid transparent;border-radius:{p['radius']}px;box-shadow:none;padding:0;font:22px 'JetBrainsMono Nerd Font'; }}
            #ghost-dock button:hover {{ background:alpha({p['accent']},0.15);border-color:{p['accent']}; }}
            """.encode())
        def cancel(self):
            if self.timer:GLib.source_remove(self.timer);self.timer=0
        def enter(self,*_):
            self.cancel()
            if self.enabled and not self.revealed:self.show()
            return False
        def leave(self,widget,event):
            if event.detail==Gdk.NotifyType.INFERIOR:return False
            if not self.pinned:
                self.cancel();self.timer=GLib.timeout_add(250,self.delayed_hide)
            return False
        def delayed_hide(self):
            self.timer=0;self.hide();return False
        def show(self):
            if self.enabled:self.revealed=True;self.panel.show_all()
        def hide(self):
            self.cancel();self.revealed=False;self.pinned=False;self.panel.hide()
        def launch(self,argv):
            self.hide()
            try:
                pid,*_=GLib.spawn_async(argv,flags=GLib.SpawnFlags.SEARCH_PATH|GLib.SpawnFlags.DO_NOT_REAP_CHILD)
                GLib.child_watch_add(pid,lambda child,status:GLib.spawn_close_pid(child))
            except GLib.Error:pass
        def handle(self,action):
            if action=="state":return json.dumps({"enabled":self.enabled,"revealed":self.revealed,"theme":self.p["label"],"layout":self.p["layout"],"backend":"gtk"})
            if action=="enable":self.enabled=True;self.edge.show_all()
            elif action=="disable":self.enabled=False;self.hide();self.edge.hide()
            elif action=="reveal":self.cancel();self.pinned=True;self.show()
            elif action=="hide":self.hide()
            elif action=="quit":GLib.idle_add(Gtk.main_quit)
            else:return "unknown action"
            return "ok"
    dock=Dock()
    def accept(*_):
        try:
            client,_=server.accept()
            with client:
                client.settimeout(.15)
                action=client.recv(128).decode().strip()
                client.sendall(dock.handle(action).encode()+b"\n")
        except (OSError,UnicodeError):pass
        return True
    GLib.io_add_watch(server.fileno(),GLib.PRIORITY_DEFAULT,GLib.IO_IN,accept)
    try:Gtk.main()
    finally:server.close();path.unlink(missing_ok=True);lock.close()
    return 0

if __name__=="__main__":
    try:
        if len(sys.argv)==2 and sys.argv[1]=="serve":sys.exit(run())
        if len(sys.argv)==2:request(sys.argv[1])
        else:sys.exit(2)
    except (OSError,KeyError,ImportError,ValueError) as exc:
        print("GhostSidebar:",exc,file=sys.stderr);sys.exit(1)
