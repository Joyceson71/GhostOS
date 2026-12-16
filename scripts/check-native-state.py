#!/usr/bin/env python3
"""Deterministic native panel telemetry and monitor-local state fixtures."""
from pathlib import Path
import sys,tempfile
ROOT=Path(__file__).resolve().parents[1]
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT/"config/ghostos"))
import native_state as n

assert n.volume("Volume: 0.42 [MUTED]")=="42% (muted)"
assert n.volume("Volume: 1.25")=="125%"
for bad in ("", "Volume: nan","Volume: -1","Volume: 9999","Volume: .1","Volume: 1.0; command"):
    assert n.volume(bad)=="Unavailable"
assert n.network("wifi:connected\nloopback:connected (externally)")=="Wi-Fi"
assert n.network("ethernet:disconnected\nwifi:unavailable")=="Disconnected"
assert n.network("")=="Unavailable"
assert n.network("wifi:connected\nethernet:connected")=="Ethernet, Wi-Fi"
assert n.memory("MemTotal: 1000 kB\nMemAvailable: 350 kB")=="65% used"
assert n.memory("MemTotal: 0 kB\nMemAvailable: 10 kB")=="Unavailable"
assert n.memory("MemTotal: 100 kB\nMemAvailable: 200 kB")=="Unavailable"
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp); power=root/"power";power.mkdir();bat=power/"BAT0";bat.mkdir()
    (bat/"type").write_text("Battery")
    (bat/"capacity").write_text("72")
    (bat/"status").write_text("Discharging")
    (root/"meminfo").write_text("MemTotal: 1000 kB\nMemAvailable: 350 kB")
    replies={("wpctl","get-volume","@DEFAULT_AUDIO_SINK@"):"Volume: 0.42 [MUTED]",
             ("wpctl","get-volume","@DEFAULT_AUDIO_SOURCE@"):"Volume: 0.80",
             ("nmcli","-t","-f","TYPE,STATE","device","status"):"wifi:connected",
             ("brightnessctl","-m","-c","backlight"):"fixture,backlight,500,50%,1000",
             ("bluetoothctl","show"):"Powered: no"}
    data=n.telemetry(lambda *args:replies.get(args,""),root,power)
    assert data=={"battery_label":"72%","battery":"72% discharging","audio":"42% (muted)","microphone":"80%",
                  "network":"Wi-Fi","brightness":"50%","bluetooth":"Off","memory":"65% used"},data
    (bat/"capacity").write_text("101")
    assert n.battery(power)==("Power","No battery data")
    assert n.telemetry(lambda *args:"",root,power)["audio"]=="Unavailable"
monitors=[dict(name="A",x=0,y=0,width=1920,height=1080,scale=1,transform=0,activeWorkspace={"id":2}),
          dict(name="B",x=1920,y=0,width=2560,height=1440,scale=2,transform=0,activeWorkspace={"id":5}),
          dict(name="C",x=-1080,y=0,width=1920,height=1080,scale=1,transform=1,activeWorkspace={"id":7})]
ws=[dict(id=1,monitor="A",windows=1),dict(id=2,monitor="A",windows=0),
    dict(id=5,monitor="B",windows=3),dict(id=7,monitor="C",windows=1),None,{"id":True,"monitor":"A","windows":1}]
assert n.monitor_state((0,0,1920,1080),monitors,ws)==("A",2,{1})
assert n.monitor_state((1920,0,1280,720),monitors,ws)==("B",5,{5})
assert n.monitor_state((-1080,0,1080,1920),monitors,ws)==("C",7,{7})
assert n.monitor_state((0,0,1920,1080),monitors+[monitors[0]],ws)==(None,None,set())
assert n.monitor_state((0,0,0,0),[{"scale":0}],ws)==(None,None,set())
assert n.workspace_snapshot(lambda *args:"invalid")==([],[])
print("Native telemetry and per-monitor workspace fixtures passed (including malformed inputs, rotation, scale, mirrored geometry).")
