#!/usr/bin/env python3
"""Test-only virtual input for a disposable nested compositor, never host input."""
import ctypes as C
import json,os,sys,time
from pathlib import Path
root=Path(os.environ.get("XDG_RUNTIME_DIR",""))
display=os.environ.get("WAYLAND_DISPLAY","")
# Require the harness's private runtime and compositor socket; reject host displays.
assert root.is_absolute() and root.parent.name.startswith("gos-") and root.name=="rt"
assert root.stat().st_uid==os.getuid() and not root.is_symlink() and root.stat().st_mode&0o077==0
assert display and "/" not in display and (root/display).is_socket()
import gi
gi.require_version("Gtk","3.0")
from gi.repository import Gtk,Gdk,GLib
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"config/ghostos"))
from native_wayland import Registry,Interface,Message,Argument,IP,P,signature
r=Registry(Gdk.Display.get_default())
def pump(seconds):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        while GLib.MainContext.default().iteration(False):pass
        time.sleep(.01)
def send(proxy,opcode,values,flags=0,iface=None):
    args=(Argument*len(values))()
    for i,(typ,v) in enumerate(values):setattr(args[i],typ,v)
    result=r.marshal(proxy,opcode,C.byref(iface) if iface is not None else None,1,flags,args if values else None)
    r.flush(r.display);return result
def methods(*pairs):
    return (Message*len(pairs))(*(Message(n.encode(),s.encode(),t) for n,s,t in pairs))
seat=pointer=manager=keyboard=kmanager=None
try:
    pump(.5)
    seat_i=Interface.in_dll(r.lib,"wl_seat_interface")
    seat=r.bind(seat_i);assert seat
    cap=C.CFUNCTYPE(None,P,P,C.c_uint32)(lambda *a:None)
    caps=(P*1)(C.cast(cap,P));assert r.add_listener(seat,caps,None)==0
    ptr_m=methods(("motion","uff",None),("motion_absolute","uuuuu",None),("button","uuu",None),
        ("axis","uuf",None),("frame","",None),("axis_source","u",None),("axis_stop","uu",None),
        ("axis_discrete","uufi",None),("destroy","",None))
    ptr_i=Interface(b"zwlr_virtual_pointer_v1",1,len(ptr_m),ptr_m,0,None)
    ptr_types=(IP*2)(C.pointer(seat_i),C.pointer(ptr_i))
    mgr_m=methods(("create_virtual_pointer","?on",ptr_types),("destroy","",None))
    mgr_i=Interface(b"zwlr_virtual_pointer_manager_v1",1,len(mgr_m),mgr_m,0,None)
    manager=r.bind(mgr_i);assert manager,"No virtual pointer manager"
    pointer=send(manager,0,[("o",seat),("n",0)],iface=ptr_i);assert pointer
    actions=json.loads(sys.argv[1])
    if any(a[0]=="key" for a in actions):
        key_m=methods(("keymap","uhu",None),("key","uuu",None),("modifiers","uuuu",None),("destroy","",None))
        key_i=Interface(b"zwp_virtual_keyboard_v1",1,len(key_m),key_m,0,None)
        key_types=(IP*2)(C.pointer(seat_i),C.pointer(key_i))
        km=methods(("create_virtual_keyboard","on",key_types))
        km_i=Interface(b"zwp_virtual_keyboard_manager_v1",1,1,km,0,None)
        kmanager=r.bind(km_i);assert kmanager,"No virtual keyboard manager"
        keyboard=send(kmanager,0,[("o",seat),("n",0)],iface=key_i);assert keyboard
        # Generate a normal XKB keymap for evdev test keycodes.
        lib=C.CDLL("libxkbcommon.so.0")
        ctx=signature(lib,"xkb_context_new",P,C.c_int)(0);assert ctx
        keymap=signature(lib,"xkb_keymap_new_from_names",P,P,P,C.c_int)(ctx,None,0);assert keymap
        raw=signature(lib,"xkb_keymap_get_as_string",P,P,C.c_int)(keymap,1)
        data=C.string_at(raw)+b"\0";C.CDLL(None).free(C.c_void_p(raw))
        signature(lib,"xkb_keymap_unref",None,P)(keymap);signature(lib,"xkb_context_unref",None,P)(ctx)
        fd=os.memfd_create("ghost-test-keymap",os.MFD_CLOEXEC)
        try:
            os.write(fd,data);os.lseek(fd,0,0);send(keyboard,0,[("u",1),("h",fd),("u",len(data))])
        finally:os.close(fd)
        pump(.2)
    for action in actions:
        now=int(time.monotonic()*1000)&0xffffffff
        if action[0]=="move":
            _,x,y,w,h=action
            assert all(type(v) is int for v in (x,y,w,h)) and 0<=x<w<=4096 and 0<=y<h<=4096
            send(pointer,1,[("u",v) for v in (now,x,y,w,h)]);send(pointer,4,[])
        elif action[0]=="button":
            state=action[1];assert state in (0,1)
            send(pointer,2,[("u",now),("u",272),("u",state)]);send(pointer,4,[])
        elif action[0]=="key":
            key=action[1];assert key in (1,15,28,57,103,105,106,108)
            send(keyboard,1,[("u",now),("u",key),("u",1)]);pump(.08)
            send(keyboard,1,[("u",now+80),("u",key),("u",0)])
        else:raise ValueError("Unsupported test action")
        pump(.22)
    print("Nested input sequence delivered",flush=True)
finally:
    if keyboard:send(keyboard,3,[],flags=1)
    if kmanager:r.destroy(kmanager)
    if pointer:send(pointer,8,[],flags=1)
    if manager:send(manager,1,[],flags=1)
    if seat:r.destroy(seat)
    r.close()
