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

assert n.cpu_usage(n.cpu_sample("cpu 10 0 10 80 0 0 0 0 2 0"),n.cpu_sample("cpu 30 0 20 150 0 0 0 0 2 0"))=="30%"
assert n.cpu_usage((1,)*8,(0,)*8)=="Unavailable"
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);cpu=root/"hwmon0";gpu=root/"hwmon1";cpu.mkdir();gpu.mkdir()
    (cpu/"name").write_text("k10temp");(cpu/"temp1_input").write_text("49375")
    (gpu/"name").write_text("amdgpu");(gpu/"temp1_input").write_text("99999")
    assert n.cpu_temperature(root)=="49.4 °C"
    (cpu/"temp1_input").write_text("900000")
    assert n.cpu_temperature(root)=="Unavailable"
rows=[{"mapped":True,"monitor":1,"address":"0x123","title":"Example <app>"},
      {"mapped":True,"monitor":0,"address":"0x456","title":"Other monitor"},
      {"mapped":True,"monitor":1,"address":"0x12; command","title":"Invalid"}]
assert n.running_apps(rows,1)==[("0x123","Example <app>")]
assert n.control_command("volume",25)==["wpctl","set-volume","@DEFAULT_AUDIO_SINK@","25%"]
assert n.control_command("brightness",5)==["brightnessctl","-c","backlight","set","5%"]
assert n.control_command("mute",None)[-1]=="toggle"
for kind,value in [("volume",101),("brightness",0),("volume",True),("mute",1),("other",50)]:
    try:n.control_command(kind,value)
    except ValueError:pass
    else:raise AssertionError((kind,value))
print("CPU delta/reset, CPU-only thermal sensors, running windows and bounded controls passed.")

detector=n.ResumeDetector(1)
assert not detector.update(1.01) and detector.update(11.0) and not detector.update(11.01)
assert n.focus_window("0x123")[0:2]==["hyprctl","eval"]
try:n.focus_window('0x123"; command')
except ValueError:pass
else:raise AssertionError("Invalid address accepted")
print("Resume-clock detection and window-address validation passed.")

# Exercise the execution boundary without changing physical audio or brightness.
import subprocess
calls=[]
def fake_run(argv,**kwargs):
    calls.append(argv);assert kwargs["timeout"]==3 and kwargs["check"] is True
assert n.apply_control("volume",35,fake_run)
assert n.apply_control("brightness",55,fake_run)
assert calls==[["wpctl","set-volume","@DEFAULT_AUDIO_SINK@","35%"],["brightnessctl","-c","backlight","set","55%"]]
def failed(*args,**kwargs):raise subprocess.TimeoutExpired("fixture",3)
assert not n.apply_control("mute",None,failed)
print("Interactive control execution boundary and backend failure passed.")

# Idle samples must not spawn secondary telemetry commands.
with tempfile.TemporaryDirectory() as temp:
    root=Path(temp);power=root/"power";power.mkdir();hwmon=root/"hwmon";hwmon.mkdir()
    (root/"meminfo").write_text("MemTotal: 1000 kB\nMemAvailable: 500 kB")
    (root/"stat").write_text("cpu 10 0 10 80 0 0 0 0\n")
    calls=[]
    def query(*argv):calls.append(argv);return ""
    sampler=n.Sampler()
    sampler.sample(query,root,power,hwmon,full=False)
    assert calls;count=len(calls)
    (root/"stat").write_text("cpu 20 0 20 160 0 0 0 0\n")
    (root/"meminfo").write_text("MemTotal: 1000 kB\nMemAvailable: 250 kB")
    result=sampler.sample(query,root,power,hwmon,full=False)
    assert len(calls)==count and result["cpu"]=="20%" and result["memory"]=="75% used"
    sampler.sample(query,root,power,hwmon,full=True);assert len(calls)>count
    sampler.reset();count=len(calls);sampler.sample(query,root,power,hwmon,full=False);assert len(calls)>count
print("Idle lightweight sampling, explicit refresh and resume reset passed.")
