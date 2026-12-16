#!/usr/bin/env python3
"""Optimization fixtures: expiry, invalidation races and incremental capture graphs."""
import json,sys,threading
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"config/ghostos"))
from native_events import QueryCache,bus_groups
from native_capture import Graph
clock=[0];calls=[]
def query(*argv):
    calls.append(argv);return str(len(calls))
cache=QueryCache(query,lambda:clock[0])
assert cache("nmcli","status")=="1"
assert cache("nmcli","status")=="1" and cache.hits==1
clock[0]=89;assert cache("nmcli","status")=="1"
clock[0]=90;assert cache("nmcli","status")=="2"
cache.invalidate("network");assert cache("nmcli","status")=="3"
assert cache("wpctl","volume")=="4"
cache.invalidate("media");assert cache("wpctl","volume")=="4"
# An invalidation during a worker query must not republish the stale entry.
started=threading.Event();release=threading.Event()
def blocked(*args):
    started.set();assert release.wait(3);return "old"
r=QueryCache(blocked)
t=threading.Thread(target=lambda:r("playerctl","-l"));t.start();assert started.wait(2)
r.invalidate("media");release.set();t.join(3);assert not t.is_alive() and not r.entries
assert bus_groups("org.freedesktop.DBus","NameOwnerChanged","/",("org.mpris.MediaPlayer2.fixture","","x"))==("media",)
assert bus_groups("org.freedesktop.DBus.Properties","PropertiesChanged","/org/mpris/MediaPlayer2",("org.mpris.MediaPlayer2.Player",{"Position":2},[]))==()
assert bus_groups("org.freedesktop.DBus.Properties","PropertiesChanged","/org/mpris/MediaPlayer2",("org.mpris.MediaPlayer2.Player",{"PlaybackStatus":"Paused"},[]))==("media",)
assert bus_groups("org.freedesktop.DBus.Properties","PropertiesChanged","/power",("org.freedesktop.UPower.PowerProfiles",{},[]))==("power",)
def item(i,kind,info):return {"id":i,"type":"PipeWire:Interface:"+kind,"info":info}
rows=[item(1,"Node",{"state":"running","props":{"media.class":"Audio/Source","node.name":"discard"}}),
      item(2,"Node",{"state":"running","props":{"media.class":"Stream/Input/Audio"}}),
      item(3,"Port",{"props":{"port.monitor":False}}),
      item(4,"Link",{"state":"active","output-node-id":1,"input-node-id":2,"output-port-id":3})]
g=Graph();data=json.dumps(rows)
assert g.feed(data[:12])==(False,False)
assert g.feed(data[12:])==(True,True)
assert g.state()=={"audio":True,"video":False}
assert "node.name" not in json.dumps(g.rows)
assert g.feed(json.dumps(rows))==(True,False)
assert g.feed(json.dumps([{"id":4,"info":None}]))==(True,True)
assert g.state()=={"audio":False,"video":False}
g.feed(json.dumps([rows[3]])+json.dumps([{"id":3,"info":None}]))
assert g.state() is None
for data in ("{}",'[{"id":"invalid"}]',"["+" "* (4*1024*1024)):
    try:Graph().feed(data)
    except ValueError:pass
    else:raise AssertionError("Invalid frame accepted")
print("Query cache expiry, event invalidation, in-flight races, incremental privacy graph and input bounds passed.")
