#!/usr/bin/env python3
"""MPRIS service fixture on a disposable session bus; no host player actions."""
import os,sys,time,subprocess
from pathlib import Path
from gi.repository import Gio,GLib
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"config/ghostos"))
from native_services import media,action_command,perform
PLAYER="org.mpris.MediaPlayer2.Player"
NAME="org.mpris.MediaPlayer2.GhostFixture"
PATH="/org/mpris/MediaPlayer2"
XML="""<node><interface name="org.mpris.MediaPlayer2">
<property name="Identity" type="s" access="read"/>
<property name="CanRaise" type="b" access="read"/>
</interface><interface name="org.mpris.MediaPlayer2.Player">
<property name="PlaybackStatus" type="s" access="read"/>
<property name="Metadata" type="a{sv}" access="read"/>
<property name="CanControl" type="b" access="read"/>
<property name="CanPlay" type="b" access="read"/>
<property name="CanPause" type="b" access="read"/>
<property name="CanGoNext" type="b" access="read"/>
<property name="CanGoPrevious" type="b" access="read"/>
<method name="PlayPause"/><method name="Next"/><method name="Previous"/>
</interface></node>"""
def serve():
    bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
    reply=bus.call_sync("org.freedesktop.DBus","/org/freedesktop/DBus","org.freedesktop.DBus","RequestName",
        GLib.Variant("(su)",(NAME,4)),GLib.VariantType.new("(u)"),Gio.DBusCallFlags.NONE,500,None)
    assert reply.unpack()[0]==1
    state={"PlaybackStatus":"Playing","title":"Ghost fixture"}
    def prop(c,s,p,i,n):
        if n=="Identity":return GLib.Variant("s","GhostFixture")
        if n=="Metadata":return GLib.Variant("a{sv}",{"xesam:title":GLib.Variant("s",state["title"]),"xesam:artist":GLib.Variant("as",["Fixture artist"]),"mpris:trackid":GLib.Variant("o","/GhostTrack")})
        if n=="PlaybackStatus":return GLib.Variant("s",state[n])
        return GLib.Variant("b",True)
    def method(c,s,p,i,m,params,invocation):
        if m=="PlayPause":state["PlaybackStatus"]="Paused" if state["PlaybackStatus"]=="Playing" else "Playing";changed="PlaybackStatus"
        elif m in ("Next","Previous"):state["title"]="Next fixture" if m=="Next" else "Previous fixture";changed="Metadata"
        else:invocation.return_dbus_error("org.freedesktop.DBus.Error.UnknownMethod","Invalid");return
        bus.emit_signal(None,PATH,"org.freedesktop.DBus.Properties","PropertiesChanged",
            GLib.Variant("(sa{sv}as)",(PLAYER,{changed:prop(None,None,None,None,changed)},[])))
        invocation.return_value(None)
    for interface in Gio.DBusNodeInfo.new_for_xml(XML).interfaces:
        bus.register_object(PATH,interface,method,prop,None)
    print("Ready",flush=True)
    GLib.MainLoop().run()
def test():
    bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
    names=bus.call_sync("org.freedesktop.DBus","/org/freedesktop/DBus","org.freedesktop.DBus","ListNames",None,
        GLib.VariantType.new("(as)"),Gio.DBusCallFlags.NONE,500,None).unpack()[0]
    assert not any(n.startswith("org.mpris.MediaPlayer2.") for n in names),"Use a fresh D-Bus session"
    with subprocess.Popen([sys.executable,"-B",__file__,"--serve"],stdout=subprocess.PIPE,text=True) as p:
        try:
            assert p.stdout.readline().strip()=="Ready"
            state=media();assert state["player"]=="GhostFixture" and state["status"]=="Playing" and state["title"]=="Ghost fixture",state
            assert perform(action_command("play-pause",player=state["player"]))
            assert media()["status"]=="Paused"
            assert perform(action_command("next",player=state["player"]))
            assert media()["title"]=="Next fixture"
            assert perform(action_command("previous",player=state["player"]))
            assert media()["title"]=="Previous fixture"
        finally:p.terminate();p.wait(timeout=5)
    assert not media()["player"]
    print("MPRIS discovery, metadata, play/pause, next/previous and disappearance passed against real D-Bus fixture.")
if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="--serve":serve()
    else:test()
