#!/usr/bin/env python3
"""GTK DBusMenu fixture, run only inside isolated graphical session."""
import os,sys,time
import gi
gi.require_version("Gtk","3.0");gi.require_version("DbusmenuGtk3","0.4")
from gi.repository import Gtk,Gio,GLib,DbusmenuGtk3
XML="""<node><interface name="com.canonical.dbusmenu">
<property name="Version" type="u" access="read"/><property name="TextDirection" type="s" access="read"/><property name="Status" type="s" access="read"/>
<property name="IconThemePath" type="as" access="read"/>
<method name="GetLayout"><arg type="i" direction="in"/><arg type="i" direction="in"/><arg type="as" direction="in"/><arg type="u" direction="out"/><arg type="(ia{sv}av)" direction="out"/></method>
<method name="GetGroupProperties"><arg type="ai" direction="in"/><arg type="as" direction="in"/><arg type="a(ia{sv})" direction="out"/></method>
<method name="AboutToShow"><arg type="i" direction="in"/><arg type="b" direction="out"/></method>
<method name="Event"><arg type="i" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="in"/><arg type="u" direction="in"/></method>
<method name="EventGroup"><arg type="a(isvu)" direction="in"/><arg type="ai" direction="out"/></method>
<signal name="LayoutUpdated"><arg type="u"/><arg type="i"/></signal>
<signal name="ItemsPropertiesUpdated"><arg type="a(ia{sv})"/><arg type="a(ias)"/></signal>
</interface></node>"""
def pump(fn):
    end=time.monotonic()+8
    while time.monotonic()<end:
        while GLib.MainContext.default().iteration(False):pass
        if fn():return
        time.sleep(.02)
    raise AssertionError("GTK DBusMenu fixture timeout")
bus=Gio.DBusConnection.new_for_address_sync(os.environ["DBUS_SESSION_BUS_ADDRESS"],Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT|Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,None,None)
events=[];calls=[]
props={0:{"children-display":GLib.Variant("s","submenu")},1:{"label":GLib.Variant("s","Fixture action"),"enabled":GLib.Variant("b",True),"visible":GLib.Variant("b",True)}}
def property_get(c,s,p,i,n):
    return {"Version":GLib.Variant("u",3),"TextDirection":GLib.Variant("s","ltr"),"Status":GLib.Variant("s","normal"),"IconThemePath":GLib.Variant("as",[])}[n]
def method(c,s,p,i,m,params,invocation):
    args=params.unpack();calls.append(m)
    if m=="GetLayout":
        child=GLib.Variant("(ia{sv}av)",(1,props[1],[]))
        root=(0,props[0],[child]) if args[0]==0 else (1,props[1],[])
        invocation.return_value(GLib.Variant("(u(ia{sv}av))",(1,root)))
    elif m=="GetGroupProperties":
        invocation.return_value(GLib.Variant("(a(ia{sv}))",([(idx,props[idx]) for idx in args[0] if idx in props],)))
    elif m=="AboutToShow":invocation.return_value(GLib.Variant("(b)",(False,)))
    elif m=="Event":events.append(tuple(args[:2]));invocation.return_value(None)
    elif m=="EventGroup":
        events.extend(tuple(event[:2]) for event in args[0]);invocation.return_value(GLib.Variant("(ai)",([],)))
    else:invocation.return_dbus_error("org.freedesktop.DBus.Error.UnknownMethod","Unsupported")
reg=bus.register_object("/FixtureMenu",Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0],method,property_get,None)
menu=DbusmenuGtk3.Menu.new(bus.get_unique_name(),"/FixtureMenu")
try:
    pump(lambda:any(isinstance(w,Gtk.MenuItem) and w.get_label()=="Fixture action" for w in menu.get_children()))
    item=next(w for w in menu.get_children() if isinstance(w,Gtk.MenuItem) and w.get_label()=="Fixture action")
    item.activate()
    try:pump(lambda:(1,"clicked") in events)
    except AssertionError:raise AssertionError((calls,events))
    assert "GetLayout" in calls
finally:menu.destroy();bus.unregister_object(reg);bus.close_sync(None)
print("GTK DBusMenu layout rendered and activated real remote fixture item.")
