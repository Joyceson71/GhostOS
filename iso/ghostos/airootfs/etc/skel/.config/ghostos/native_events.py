"""Bounded query cache and coalesced desktop event invalidation."""
import threading
import time

def group(argv):
    exe=argv[0]
    return {"wpctl":"audio","brightnessctl":"brightness","nmcli":"network","bluetoothctl":"bluetooth",
            "playerctl":"media","powerprofilesctl":"power","dunstctl":"notices"}.get(exe)

class QueryCache:
    def __init__(self,query,clock=time.monotonic):
        self.query=query;self.clock=clock;self.lock=threading.Lock()
        self.entries={};self.epochs={};self.calls=0;self.hits=0
    def invalidate(self,*groups):
        with self.lock:
            for key in groups:self.epochs[key]=self.epochs.get(key,0)+1
            self.entries={k:v for k,v in self.entries.items() if group(k) not in groups}
    def __call__(self,*argv):
        kind=group(argv)
        if kind is None:return self.query(*argv)
        # Reconcile missed signals; short-lived audio/brightness values retain bounded staleness.
        ttl={"audio":30,"brightness":30,"network":90,"bluetooth":90,"media":30,"power":90,"notices":30}[kind]
        with self.lock:
            stamp=self.clock();entry=self.entries.get(argv)
            if entry and stamp-entry[0]<(ttl if entry[1] else min(15,ttl)):
                self.hits+=1;return entry[1]
            epoch=self.epochs.get(kind,0);self.calls+=1
        value=self.query(*argv)
        with self.lock:
            if self.epochs.get(kind,0)==epoch:
                if len(self.entries)>=128:self.entries.pop(next(iter(self.entries)))
                self.entries[argv]=(self.clock(),value)
        return value

def bus_groups(interface,member,path,params):
    """Only relevant desktop signals; never run a command from bus input."""
    if interface=="org.freedesktop.DBus" and member=="NameOwnerChanged":
        if not isinstance(params,tuple) or len(params)!=3:return ()
        name=params[0]
        if not isinstance(name,str):return ()
        if name.startswith("org.mpris.MediaPlayer2."):return ("media",)
        return {"org.freedesktop.Notifications":("notices",),"org.dunstproject.cmd0":("notices",),
                "org.freedesktop.NetworkManager":("network",),"org.bluez":("bluetooth",),
                "net.hadess.PowerProfiles":("power",),"org.freedesktop.UPower.PowerProfiles":("power",),"org.freedesktop.UPower":("battery",)}.get(name,())
    if interface=="org.freedesktop.DBus.Properties" and member=="PropertiesChanged":
        if not isinstance(params,tuple) or not params or not isinstance(params[0],str):return ()
        iface=params[0]
        if iface.startswith("org.mpris.MediaPlayer2") and path=="/org/mpris/MediaPlayer2":
            # Ignore Position-only traffic.
            if len(params)>1 and isinstance(params[1],dict) and set(params[1])=={"Position"}:return ()
            return ("media",)
        if iface.startswith("org.freedesktop.NetworkManager"):return ("network",)
        if iface=="org.bluez.Adapter1":return ("bluetooth",)
        if iface in ("net.hadess.PowerProfiles","org.freedesktop.UPower.PowerProfiles"):return ("power",)
        if iface.startswith("org.freedesktop.UPower"):return ("battery",)
        if iface=="org.dunstproject.cmd0":return ("notices",)
    if interface=="org.freedesktop.Notifications" and member in ("NotificationClosed","ActionInvoked"):return ("notices",)
    if interface=="org.dunstproject.cmd0":return ("notices",)
    if interface=="org.freedesktop.DBus.ObjectManager" and path=="/" and member in ("InterfacesAdded","InterfacesRemoved"):
        return ("bluetooth",)
    return ()

class BusEvents:
    def __init__(self,changed):
        from gi.repository import Gio,GLib
        self.GL=GLib;self.changed=changed;self.subs=[];self.pending=set();self.timer=0
        for kind in (Gio.BusType.SESSION,Gio.BusType.SYSTEM):
            try:bus=Gio.bus_get_sync(kind,None)
            except GLib.Error:continue
            for interface,member in (("org.freedesktop.DBus","NameOwnerChanged"),
                 ("org.freedesktop.DBus.Properties","PropertiesChanged"),
                 ("org.freedesktop.Notifications",None),("org.dunstproject.cmd0",None),
                 ("org.freedesktop.DBus.ObjectManager",None)):
                ident=bus.signal_subscribe("org.freedesktop.DBus" if interface=="org.freedesktop.DBus" else None,
                    interface,member,None,None,Gio.DBusSignalFlags.NONE,self.event)
                self.subs.append((bus,ident))
    def event(self,conn,sender,path,interface,member,parameters):
        groups=bus_groups(interface,member,path,parameters.unpack())
        if groups:
            self.pending.update(groups)
            if not self.timer:self.timer=self.GL.timeout_add(180,self.flush)
    def flush(self):
        self.timer=0;groups=tuple(self.pending);self.pending.clear()
        self.changed(groups);return False
    def close(self):
        if self.timer:self.GL.source_remove(self.timer);self.timer=0
        for bus,ident in self.subs:bus.signal_unsubscribe(ident)
        self.subs.clear()

class WorkspaceFeed:
    """One compositor IPC event connection and one shared snapshot per burst."""
    EVENTS={"workspace","workspacev2","openwindow","closewindow","movewindow","movewindowv2",
            "focusedmon","focusedmonv2","windowtitle","windowtitlev2","monitoradded","monitoraddedv2",
            "monitorremoved","moveworkspace","moveworkspacev2","createworkspace","createworkspacev2",
            "destroyworkspace","destroyworkspacev2","configreloaded"}
    def __init__(self,changed):
        import socket,os,re
        from pathlib import Path
        from gi.repository import GLib
        self.GL=GLib;self.changed=changed;self.sock=None;self.watch=0;self.timer=0;self.buffer=b""
        sig=os.environ.get("HYPRLAND_INSTANCE_SIGNATURE","")
        self.path=Path(os.environ.get("XDG_RUNTIME_DIR","/nonexistent"))/"hypr"/sig/".socket2.sock" if re.fullmatch(r"[A-Za-z0-9_]+",sig) else None
        self.connect()
    def connect(self):
        import socket
        if self.sock or not self.path:return
        sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);sock.settimeout(.15)
        try:
            sock.connect(str(self.path));sock.setblocking(False);self.sock=sock
            self.watch=self.GL.io_add_watch(sock.fileno(),self.GL.PRIORITY_DEFAULT,self.GL.IO_IN|self.GL.IO_HUP|self.GL.IO_ERR,self.event)
        except OSError:sock.close()
    def request(self):
        if not self.timer:self.timer=self.GL.timeout_add(120,self.flush)
    def flush(self):
        self.timer=0;self.changed();return False
    def event(self,fd,condition):
        try:data=self.sock.recv(16384)
        except BlockingIOError:return True
        except OSError:data=b""
        if not data or condition&(self.GL.IO_HUP|self.GL.IO_ERR):
            self.sock.close();self.sock=None;self.watch=0;self.buffer=b"";self.request();return False
        self.buffer+=data
        if len(self.buffer)>65536:self.buffer=b"";self.request();return True
        lines=self.buffer.split(b"\n");self.buffer=lines.pop()
        if any(line.partition(b">>")[0].decode("ascii","ignore") in self.EVENTS for line in lines):self.request()
        return True
    def close(self):
        if self.watch:self.GL.source_remove(self.watch)
        if self.timer:self.GL.source_remove(self.timer)
        if self.sock:self.sock.close()
        self.sock=None;self.watch=self.timer=0
