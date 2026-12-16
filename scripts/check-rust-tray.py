#!/usr/bin/env python3
"""Test actual Rust tray watcher against a private nested session bus."""
import importlib.util,os,sys,time
from pathlib import Path
from gi.repository import Gio,GLib
sys.dont_write_bytecode=True
spec=importlib.util.spec_from_file_location("fixture",Path(__file__).with_name("check-native-tray.py"))
fixture=importlib.util.module_from_spec(spec);spec.loader.exec_module(fixture)
assert Path(os.environ["XDG_RUNTIME_DIR"]).parent.name.startswith("gos-"),"Nested test only"
log=Path(sys.argv[1])
def counts():return [int(l.split()[1]) for l in log.read_text().splitlines() if l.startswith("RUST_TRAY ")]
def registered(bus):
    return bus.call_sync(fixture.NAME,fixture.PATH,"org.freedesktop.DBus.Properties","Get",
        GLib.Variant("(ss)",(fixture.NAME,"RegisteredStatusNotifierItems")),
        GLib.VariantType.new("(v)"),Gio.DBusCallFlags.NO_AUTO_START,1000,None).unpack()[0]
fixture.pump(lambda:counts() and counts()[-1]==0)
other=fixture.connection();item=fixture.connection()
try:
    values,events=fixture.fake_item(item)
    key=item.get_unique_name()+"/Fixture"
    assert not fixture.register(other,key)
    assert fixture.register(item,"/Fixture")
    assert fixture.register(item,"/Fixture")
    assert registered(other)==[key]
    fixture.pump(lambda:counts()[-1]==1)
    values["Status"]="Passive";item.emit_signal(None,"/Fixture",fixture.ITEM,"NewTitle",None)
    fixture.pump(lambda:counts()[-1]==0)
    assert registered(other)==[key]
    values["Status"]="Active";item.emit_signal(None,"/Fixture",fixture.ITEM,"NewTitle",None)
    fixture.pump(lambda:counts()[-1]==1)
    item.close_sync(None)
    fixture.pump(lambda:counts()[-1]==0)
    assert registered(other)==[]
finally:
    if not item.is_closed():item.close_sync(None)
    other.close_sync(None)
print("PASS Rust StatusNotifier registration, spoof rejection, deduplication, passive/active update and disconnect")
