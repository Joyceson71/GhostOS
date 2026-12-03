#!/usr/bin/env python3
"""Hardware and adaptive policy fixtures; no actual compositor or systemd changes."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

root=Path(__file__).resolve().parents[1]
source=(root/"tools/ghost-hardware").read_text().split("<<'PYTHON'\n",1)[1].rsplit("\nPYTHON\n",1)[0]
m={"__name__":"fixture"}
exec(compile(source,"ghost-hardware","exec"),m)

with tempfile.TemporaryDirectory() as temp:
    base=Path(temp)
    sysroot=base/"sys"
    procroot=base/"proc"
    def write(path,value):
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(value+"\n")
    write(procroot/"meminfo","MemTotal:       7397376 kB")
    write(procroot/"cpuinfo","model name : Test AMD CPU")
    gpu=sysroot/"class/drm/card1/device"
    write(gpu/"vendor","0x1002")
    write(gpu/"device","0x1506")
    (gpu/"driver").symlink_to("/fixture/drivers/amdgpu")
    write(sysroot/"class/power_supply/AC/type","Mains")
    write(sysroot/"class/power_supply/AC/online","1")
    write(sysroot/"class/power_supply/BAT/type","Battery")
    write(sysroot/"class/power_supply/BAT/status","Charging")
    def detect():
        return m["detect"](sysroot,procroot)
    info=detect()
    assert info["gpus"][0]["vendor"]=="AMD" and info["gpus"][0]["driver"]=="amdgpu"
    assert info["ram_mib"]==7224 and info["power"]=="ac"
    assert m["recommend"](info)[0]=="balanced"
    write(sysroot/"class/power_supply/AC/online","0")
    write(sysroot/"class/power_supply/BAT/status","Discharging")
    assert detect()["power"]=="battery" and m["recommend"](detect())[0]=="lightweight"
    write(sysroot/"class/power_supply/AC/online","1")
    write(sysroot/"class/power_supply/BAT/status","Charging")
    write(procroot/"meminfo","MemTotal:       4000000 kB")
    assert m["recommend"](detect())[0]=="lightweight"
    write(procroot/"meminfo","MemTotal:       16777216 kB")
    for vendor,driver,expected in (("0x8086","i915","balanced"),("0x10de","nvidia","balanced"),("0x1af4","virtio_gpu","lightweight"),("0x1002","simple-framebuffer","lightweight")):
        write(gpu/"vendor",vendor)
        (gpu/"driver").unlink()
        (gpu/"driver").symlink_to("/fixture/drivers/"+driver)
        assert m["recommend"](detect())[0]==expected
    shutil.rmtree(sysroot/"class/power_supply")
    assert detect()["power"]=="desktop"
    (gpu/"driver").unlink()
    assert m["recommend"](detect())[0]=="lightweight"
    # Mock session and timer commands. Simulate AC/battery without touching real hardware.
    bindir=base/"bin"; bindir.mkdir()
    helper=base/"tools"; helper.mkdir()
    shutil.copy2(root/"tools/ghost-control",helper/"ghost-control")
    stub=helper/"ghost-hardware"
    stub.write_text('#!/bin/bash\ncat "$RECOMMEND"\n'); stub.chmod(0o755)
    for name,body in {
        "hyprctl": '#!/bin/bash\nprintf "hyprctl %s\\n" "$*" >> "$EVENTS"\nif [[ "$1" == reload ]]; then echo ok; elif [[ "$1" == configerrors && -f "$FAIL_RELOAD" ]]; then echo "fixture error"; fi\nexit 0\n',
        "systemctl": '#!/bin/bash\nprintf "systemctl %s\\n" "$*" >> "$EVENTS"\nif [[ "$*" == *is-active* ]]; then test -f "$TIMER"; elif [[ "$*" == *stop* ]]; then rm -f "$TIMER"; fi\n',
        "systemd-run": '#!/bin/bash\nprintf "systemd-run %s\\n" "$*" >> "$EVENTS"\ntouch "$TIMER"\n',
    }.items():
        p=bindir/name; p.write_text(body); p.chmod(0o755)
    config=base/"config"
    env=dict(os.environ,PATH=str(bindir)+":"+os.environ["PATH"],XDG_CONFIG_HOME=str(config),HYPRLAND_INSTANCE_SIGNATURE="fixture",WAYLAND_DISPLAY="fixture",EVENTS=str(base/"events"),RECOMMEND=str(base/"recommended"),TIMER=str(base/"timer"),FAIL_RELOAD=str(base/"fail-reload"))
    def run(*args):
        return subprocess.check_output(["bash",str(helper/"ghost-control"),*args],env=env,text=True)
    write(base/"recommended","balanced")
    run("performance","auto")
    assert (config/"ghostos/performance-mode").read_text()=="auto\n"
    assert (config/"ghostos/performance-effective").read_text()=="balanced\n"
    assert (base/"timer").exists()
    before=(base/"events").read_text().count("hyprctl reload")
    run("performance-refresh")
    assert (base/"events").read_text().count("hyprctl reload")==before
    write(base/"recommended","lightweight")
    run("performance-refresh")
    assert (config/"ghostos/performance-effective").read_text()=="lightweight\n"
    assert (base/"events").read_text().count("hyprctl reload")==before+1
    write(base/"recommended","balanced")
    (base/"fail-reload").touch()
    result=subprocess.run(["bash",str(helper/"ghost-control"),"performance-refresh"],env=env,capture_output=True)
    assert result.returncode==1
    assert (config/"ghostos/performance-effective").read_text()=="lightweight\n"
    (base/"fail-reload").unlink()
    run("performance","balanced")
    assert not (base/"timer").exists()
    run("performance-refresh")
    assert "effective: balanced" in run("status")
print("Hardware and adaptive performance fixtures passed: AMD/Intel/NVIDIA, battery/AC, low RAM, virtual GPU, timer, unchanged-state suppression and manual override.")
