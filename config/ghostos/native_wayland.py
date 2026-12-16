"""Wayland idle-inhibit v1 on the existing GTK3 Wayland surface.

The stable libwayland-client C ABI is used because GTK3 has no introspected
Wayland surface API on this distribution. All calls are on the GTK main
thread; a private event queue prevents stealing GDK's events. No extra
window, connection, root access, or system sleep inhibitor is created.
"""
import ctypes as C
from gi.repository import GLib

P=C.c_void_p
U=C.c_uint32
class Interface(C.Structure):pass
IP=C.POINTER(Interface)
class Message(C.Structure):
    _fields_=[("name",C.c_char_p),("signature",C.c_char_p),("types",C.POINTER(IP))]
Interface._fields_=[("name",C.c_char_p),("version",C.c_int),("method_count",C.c_int),
    ("methods",C.POINTER(Message)),("event_count",C.c_int),("events",C.POINTER(Message))]
class Argument(C.Union):
    _fields_=[("u",U),("i",C.c_int32),("s",C.c_char_p),("o",P),("n",U),("a",P),("h",C.c_int32)]
GLOBAL=C.CFUNCTYPE(None,P,P,U,C.c_char_p,U)
REMOVED=C.CFUNCTYPE(None,P,P,U)
capsule=C.pythonapi.PyCapsule_GetPointer
capsule.argtypes=[C.py_object,C.c_char_p];capsule.restype=P

def signature(lib,name,ret,*args):
    fn=getattr(lib,name);fn.argtypes=list(args);fn.restype=ret;return fn

class Registry:
    def __init__(self,display,changed=lambda:None):
        if display is None or display.__gtype__.name!="GdkWaylandDisplay":
            raise ValueError("GTK Wayland display required")
        self.lib=C.CDLL("libwayland-client.so.0")
        self.gdk=C.CDLL("libgdk-3.so.0")
        self.display=signature(self.gdk,"gdk_wayland_display_get_wl_display",P,P)(capsule(display.__gpointer__,None))
        if not self.display:raise ValueError("Missing Wayland display")
        self.marshal=signature(self.lib,"wl_proxy_marshal_array_flags",P,P,U,IP,U,U,C.POINTER(Argument))
        self.destroy=signature(self.lib,"wl_proxy_destroy",None,P)
        self.add_listener=signature(self.lib,"wl_proxy_add_listener",C.c_int,P,C.POINTER(P),P)
        self.flush=signature(self.lib,"wl_display_flush",C.c_int,P)
        self.surface=signature(self.gdk,"gdk_wayland_window_get_wl_surface",P,P)
        self.queue=signature(self.lib,"wl_display_create_queue",P,P)(self.display)
        if not self.queue:raise RuntimeError("Cannot create private Wayland queue")
        self.queue_destroy=signature(self.lib,"wl_event_queue_destroy",None,P)
        self.dispatch=signature(self.lib,"wl_display_dispatch_queue_pending",C.c_int,P,P)
        self.globals={};self.changed=changed;self.closed=False
        wrapper=signature(self.lib,"wl_proxy_create_wrapper",P,P)(self.display)
        if not wrapper:
            self.queue_destroy(self.queue);raise RuntimeError("Cannot wrap Wayland display")
        signature(self.lib,"wl_proxy_set_queue",None,P,P)(wrapper,self.queue)
        try:self.registry=self.marshal(wrapper,1,C.byref(Interface.in_dll(self.lib,"wl_registry_interface")),1,0,(Argument*1)())
        finally:signature(self.lib,"wl_proxy_wrapper_destroy",None,P)(wrapper)
        if not self.registry:
            self.queue_destroy(self.queue);raise RuntimeError("Cannot create Wayland registry")
        @GLOBAL
        def announced(data,proxy,name,interface,version):
            self.globals[name]=(interface,version)
        @REMOVED
        def removed(data,proxy,name):
            self.globals.pop(name,None)
        self.callbacks=(announced,removed)
        self.listeners=(P*2)(*(C.cast(cb,P) for cb in self.callbacks))
        if self.add_listener(self.registry,self.listeners,None)!=0:
            self.destroy(self.registry);self.queue_destroy(self.queue);raise RuntimeError("Cannot listen to registry")
        self.timer=GLib.timeout_add(100,self.poll)
        self.flush(self.display)
    def poll(self):
        if self.closed:return False
        before=dict(self.globals)
        if self.dispatch(self.display,self.queue)<0:return False
        if before!=self.globals:self.changed()
        return True
    def bind(self,interface):
        for name,(kind,version) in self.globals.items():
            if kind==interface.name and version>=1:
                args=(Argument*4)()
                args[0].u=name;args[1].s=interface.name;args[2].u=1
                return self.marshal(self.registry,0,C.byref(interface),1,0,args)
        return None
    def destructor(self,proxy):
        if proxy:self.marshal(proxy,0,None,1,1,None);self.flush(self.display)
    def close(self):
        if self.closed:return
        self.closed=True
        GLib.source_remove(self.timer);self.destroy(self.registry);self.queue_destroy(self.queue)
        self.flush(self.display)

class CompositorIdle:
    def __init__(self,display,changed):
        self.changed=changed;self.enabled=False;self.manager=None;self.leases={};self.closed=False
        self.registry=Registry(display,self.update_globals)
        surface=Interface.in_dll(self.registry.lib,"wl_surface_interface")
        self.inhibitor_methods=(Message*1)(Message(b"destroy",b"",None))
        self.inhibitor=Interface(b"zwp_idle_inhibitor_v1",1,1,self.inhibitor_methods,0,None)
        self.types=(IP*2)(C.pointer(self.inhibitor),C.pointer(surface))
        self.manager_methods=(Message*2)(Message(b"destroy",b"",None),Message(b"create_inhibitor",b"no",self.types))
        self.interface=Interface(b"zwp_idle_inhibit_manager_v1",1,2,self.manager_methods,0,None)
    @property
    def available(self):return bool(self.manager)
    def update_globals(self):
        if self.closed:return
        found=any(kind==self.interface.name for kind,version in self.registry.globals.values())
        if not found and self.manager:
            self.disable();self.registry.destructor(self.manager);self.manager=None
        if found and not self.manager:self.manager=self.registry.bind(self.interface)
        self.changed()
    def add(self,window):
        if not self.enabled or not self.manager or window in self.leases:return
        gdk=window.get_window()
        if gdk is None or gdk.__gtype__.name!="GdkWaylandWindow":return
        surface=self.registry.surface(capsule(gdk.__gpointer__,None))
        if not surface:return
        args=(Argument*2)();args[1].o=surface
        proxy=self.registry.marshal(self.manager,1,C.byref(self.inhibitor),1,0,args)
        if proxy:self.leases[window]=proxy
        self.registry.flush(self.registry.display)
    def remove(self,window):
        self.registry.destructor(self.leases.pop(window,None))
    def disable(self):
        self.enabled=False
        for window in list(self.leases):self.remove(window)
    def toggle(self,windows):
        if not self.available or self.closed:return
        if self.enabled:self.disable()
        else:
            self.enabled=True
            for window in windows:self.add(window)
            if not self.leases:self.enabled=False
        self.changed()
    def close(self):
        if self.closed:return
        self.closed=True;self.disable()
        self.registry.destructor(self.manager);self.manager=None;self.registry.close()
