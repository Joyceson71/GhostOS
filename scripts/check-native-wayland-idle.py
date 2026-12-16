#!/usr/bin/env python3
"""Live nested-Wayland idle protocol qualification. No host power changes."""
import os,sys,time
from pathlib import Path
import ctypes as C
import gi
gi.require_version("Gtk","3.0");gi.require_version("GtkLayerShell","0.1")
from gi.repository import Gtk,Gdk,GLib,GtkLayerShell as Layer
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"config/ghostos"))
from native_wayland import CompositorIdle,Interface,Message,Argument,IP,P

def pump(fn,timeout=6):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        while GLib.MainContext.default().iteration(False):pass
        if fn():return True
        time.sleep(.02)
    return False
assert Path(os.environ["XDG_RUNTIME_DIR"]).parent.name.startswith("gos-"),"nested test only"
assert Layer.is_supported()
win=Gtk.Window();win.set_default_size(100,40)
Layer.init_for_window(win);Layer.set_namespace(win,"ghost-idle-test")
Layer.set_anchor(win,Layer.Edge.TOP,True)
win.add(Gtk.Label(label="Idle test"));win.show_all()
idle=CompositorIdle(Gdk.Display.get_default(),lambda:None)
r=idle.registry
observer=notifier=seat=None
try:
    assert pump(lambda:idle.available and win.get_mapped()),r.globals
    # ext-idle-notify v1: a short compositor idle timeout that honors inhibitors.
    seat_iface=Interface.in_dll(r.lib,"wl_seat_interface")
    seat=r.bind(seat_iface);assert seat
    # Drain wl_seat capabilities/name if sent; seat v1 only advertises capabilities.
    cap_cb=C.CFUNCTYPE(None,P,P,C.c_uint32)(lambda *args:None)
    cap_listener=(P*1)(C.cast(cap_cb,P));assert r.add_listener(seat,cap_listener,None)==0
    methods=(Message*1)(Message(b"destroy",b"",None))
    events=(Message*2)(Message(b"idled",b"",None),Message(b"resumed",b"",None))
    notification=Interface(b"ext_idle_notification_v1",1,1,methods,2,events)
    types=(IP*3)(C.pointer(notification),IP(),C.pointer(seat_iface))
    manager_methods=(Message*2)(Message(b"destroy",b"",None),Message(b"get_idle_notification",b"nuo",types))
    manager=Interface(b"ext_idle_notifier_v1",1,2,manager_methods,0,None)
    notifier=r.bind(manager);assert notifier
    transitions=[]
    callback=C.CFUNCTYPE(None,P,P)
    idled=callback(lambda *args:transitions.append("idled"))
    resumed=callback(lambda *args:transitions.append("resumed"))
    listeners=(P*2)(C.cast(idled,P),C.cast(resumed,P))
    idle.toggle([win]);assert idle.enabled and len(idle.leases)==1
    args=(Argument*3)();args[1].u=1200;args[2].o=seat
    observer=r.marshal(notifier,1,C.byref(notification),1,0,args);assert observer
    assert r.add_listener(observer,listeners,None)==0;r.flush(r.display)
    assert not pump(lambda:"idled" in transitions,2.5),transitions
    idle.toggle([win]);assert not idle.enabled and not idle.leases
    assert pump(lambda:"idled" in transitions,5),transitions
    print("PASS actual compositor idle notification suppressed while surface inhibitor held, delivered after release")
    idle.toggle([win]);assert len(idle.leases)==1
    idle.remove(win);assert not idle.leases
    print("PASS surface lease removal")
finally:
    if observer:r.destructor(observer)
    if notifier:r.destructor(notifier)
    if seat:r.destroy(seat)
    idle.close();win.destroy()
