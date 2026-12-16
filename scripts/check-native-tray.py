#!/usr/bin/env python3
"""Run with dbus-run-session. Real D-Bus protocol fixtures, no host session access."""
import os,sys,time
from pathlib import Path
from gi.repository import Gio,GLib
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"config/ghostos"))
from native_tray import Tray,NAME,PATH,ITEM,item_target,icon_pixmap
XML="""<node><interface name="org.kde.StatusNotifierItem">
<property name="Title" type="s" access="read"/><property name="IconName" type="s" access="read"/>
<property name="Menu" type="o" access="read"/><property name="IconPixmap" type="a(iiay)" access="read"/>
<property name="Status" type="s" access="read"/><property name="ItemIsMenu" type="b" access="read"/>
<method name="Activate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
<method name="ContextMenu"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
<signal name="NewTitle"/>
</interface></node>"""
def pump(predicate,timeout=5):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        while GLib.MainContext.default().iteration(False):pass
        if predicate():return
        time.sleep(.02)
    raise AssertionError("D-Bus fixture timeout")
def connection():
    return Gio.DBusConnection.new_for_address_sync(os.environ["DBUS_SESSION_BUS_ADDRESS"],
        Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT|Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,None,None)
def fake_item(bus):
    values={"Title":"Ghost fixture","IconName":"dialog-information","Status":"Active","ItemIsMenu":False,"Menu":"/FixtureMenu","IconPixmap":[(1,1,[128,10,20,30])]}
    events=[]
    def prop(c,s,p,i,n):return GLib.Variant({"ItemIsMenu":"b","Menu":"o","IconPixmap":"a(iiay)"}.get(n,"s"),values[n])
    def method(c,s,p,i,m,params,invocation):events.append(m);invocation.return_value(None)
    reg=bus.register_object("/Fixture",Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0],method,prop,None)
    assert reg
    return values,events
def register(bus,value):
    replies=[]
    def done(c,r,*_):
        try:c.call_finish(r);replies.append(True)
        except GLib.Error:replies.append(False)
    bus.call(NAME,PATH,NAME,"RegisterStatusNotifierItem",GLib.Variant("(s)",(value,)),None,Gio.DBusCallFlags.NO_AUTO_START,2000,None,done)
    pump(lambda:replies)
    return replies[0]
def main():
    if len(sys.argv)>1 and sys.argv[1]=="--resume":
        # Never emit simulated logind signals on the real system bus.
        assert os.environ.get("DBUS_SYSTEM_BUS_ADDRESS")==os.environ.get("DBUS_SESSION_BUS_ADDRESS")
        b=connection()
        result=b.call_sync("org.freedesktop.DBus","/org/freedesktop/DBus","org.freedesktop.DBus","RequestName",
            GLib.Variant("(su)",("org.freedesktop.login1",4)),GLib.VariantType.new("(u)"),Gio.DBusCallFlags.NONE,500,None)
        assert result.unpack()[0]==1
        for _ in range(5):
            for sleeping in (True,False):
                b.emit_signal(None,"/org/freedesktop/login1","org.freedesktop.login1.Manager","PrepareForSleep",
                    GLib.Variant("(b)",(sleeping,)));b.flush_sync(None);time.sleep(.35)
        b.close_sync(None);return
    if len(sys.argv)>1 and sys.argv[1]=="--item":
        b=connection();fake_item(b);assert register(b,"/Fixture");GLib.MainLoop().run();return
    # Require a fresh bus; refuse to operate if an existing watcher is present.
    b=connection()
    existing=b.call_sync("org.freedesktop.DBus","/org/freedesktop/DBus","org.freedesktop.DBus","NameHasOwner",
        GLib.Variant("(s)",(NAME,)),GLib.VariantType.new("(b)"),Gio.DBusCallFlags.NONE,500,None).unpack()[0]
    assert not existing,"Run under a fresh dbus-run-session"
    # First prove that an existing watcher is not displaced.
    b.call_sync("org.freedesktop.DBus","/org/freedesktop/DBus","org.freedesktop.DBus","RequestName",
        GLib.Variant("(su)",(NAME,4)),None,Gio.DBusCallFlags.NONE,500,None)
    denied=Tray(lambda:None);assert not denied.owned;denied.close()
    b.call_sync("org.freedesktop.DBus","/org/freedesktop/DBus","org.freedesktop.DBus","ReleaseName",
        GLib.Variant("(s)",(NAME,)),None,Gio.DBusCallFlags.NONE,500,None)
    assert icon_pixmap([(1,1,[128,10,20,30])])==(1,1,bytes([10,20,30,128]))
    assert icon_pixmap([(129,1,[0]*516),(2,2,[0]*4)]) is None
    tray=Tray(lambda:None)
    try:
        assert tray.owned
        item=connection();values,events=fake_item(item)
        key=item.get_unique_name()+"/Fixture"
        assert not register(b,key)
        assert register(item,"/Fixture");assert register(item,"/Fixture")
        pump(lambda:tray.items.get(key,{}).get("title")=="Ghost fixture")
        assert len(tray.items)==1 and tray.items[key]["icon"]=="dialog-information"
        assert tray.items[key]["menu"]=="/FixtureMenu" and tray.items[key]["pixmap"]==(1,1,bytes([10,20,30,128]))
        tray.activate(key);tray.activate(key,True)
        pump(lambda:events==["Activate","ContextMenu"])
        values["Title"]="Updated";values["Status"]="NeedsAttention"
        item.emit_signal(None,"/Fixture",ITEM,"NewTitle",None)
        pump(lambda:tray.items[key]["title"]=="Updated" and tray.items[key]["status"]=="NeedsAttention")
        item.close_sync(None);pump(lambda:not tray.items)
    finally:tray.close();b.close_sync(None)
    print("Native tray ownership, spoof rejection, registration, deduplication, activation, property updates and disconnect passed.")
if __name__=="__main__":main()
