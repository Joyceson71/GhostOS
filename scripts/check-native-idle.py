#!/usr/bin/env python3
"""Exercise real Unix-FD passing on a disposable D-Bus session, never host logind."""
import os,sys,time
from pathlib import Path
from gi.repository import Gio,GLib
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"config/ghostos"))
from native_idle import IdleLease
XML="""<node><interface name="org.freedesktop.login1.Manager"><method name="Inhibit">
<arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/>
<arg type="h" direction="out"/></method></interface></node>"""
def pump(fn):
    end=time.monotonic()+5
    while time.monotonic()<end:
        while GLib.MainContext.default().iteration(False):pass
        if fn():return
        time.sleep(.02)
    raise AssertionError("Idle inhibitor fixture timeout")
def connection():
    return Gio.DBusConnection.new_for_address_sync(os.environ["DBUS_SESSION_BUS_ADDRESS"],
        Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT|Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,None,None)
server=connection();client=connection()
reply=server.call_sync("org.freedesktop.DBus","/org/freedesktop/DBus","org.freedesktop.DBus","RequestName",
    GLib.Variant("(su)",("org.freedesktop.login1",4)),GLib.VariantType.new("(u)"),Gio.DBusCallFlags.NONE,500,None)
assert reply.unpack()[0]==1
pipes=[];requests=[]
def method(conn,sender,path,interface,method,params,invocation):
    requests.append(params.unpack())
    r,w=os.pipe();pipes.append(r);os.set_blocking(r,False)
    fds=Gio.UnixFDList.new();index=fds.append(w);os.close(w)
    invocation.return_value_with_unix_fd_list(GLib.Variant("(h)",(index,)),fds)
reg=server.register_object("/org/freedesktop/login1",Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0],method,None,None)
lease=IdleLease(client,lambda:None)
def eof(fd):
    try:return os.read(fd,1)==b""
    except BlockingIOError:return False
try:
    lease.toggle();pump(lambda:lease.fd is not None)
    assert requests[0][0]=="idle" and requests[0][-1]=="block"
    assert not os.get_inheritable(lease.fd) and not eof(pipes[0])
    lease.toggle();pump(lambda:eof(pipes[0]));assert lease.fd is None
    lease.toggle();pump(lambda:lease.fd is not None)
    lease.close();pump(lambda:eof(pipes[1]))
finally:
    lease.close();server.unregister_object(reg)
    for fd in pipes:os.close(fd)
    client.close_sync(None);server.close_sync(None)
print("Native idle inhibitor acquired/released real Unix FD; idle only, close releases lease.")
