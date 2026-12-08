#!/usr/bin/env python3
"""Validate dialog layouts and power actions without touching the running session."""
import json, os, shutil, subprocess, tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    temp=Path(tmp); config=temp/"config"; shutil.copytree(root/"config",config)
    env=dict(os.environ,XDG_CONFIG_HOME=str(config))
    for name in json.loads((config/"ghostos/themes.json").read_text()):
        subprocess.run(["bash",str(root/"tools/ghost-theme"),"--prepare",str(config),name],check=True,stdout=subprocess.DEVNULL)
        base=(config/"rofi/ghost-theme.rasi").read_text()
        assert "expand: false;" in base and "dynamic: true;" in base
        for variant in ("ghost-theme","ghost-power","ghost-confirm","ghost-menu","ghost-clipboard"):
            path=config/"rofi"/(variant+".rasi")
            assert path.is_file()
            if shutil.which("rofi"):
                res=subprocess.run(["rofi","-theme",str(path),"-dump-theme"],env=env,text=True,capture_output=True)
                assert res.returncode==0 and not res.stderr,(name,variant,res.stderr)
    power=(config/"rofi/ghost-power.rasi").read_text()
    assert "inputbar" not in power and "columns: 1" in power
    confirm=(config/"rofi/ghost-confirm.rasi").read_text()
    assert "inputbar" not in confirm and "columns: 2" in confirm
    bin=temp/"bin";bin.mkdir()
    stub=bin/"mock"
    stub.write_text(r"""#!/usr/bin/env python3
import json,os,sys
from pathlib import Path
name=Path(sys.argv[0]).name
log=Path(os.environ["DIALOG_LOG"])
args=sys.argv[1:]
with log.open("a") as f: f.write(json.dumps([name,*args])+"\n")
if name=="rofi":
    choices=sys.stdin.read().splitlines()
    assert "-no-custom" in args and choices[0]=="Cancel"
    result=os.environ["CHOICE"] if "ghost-power.rasi" in args[args.index("-theme")+1] else os.environ["CONFIRM"]
    if result=="escape": sys.exit(1)
    print(result)
""")
    stub.chmod(0o755)
    for name in ("rofi","systemctl","hyprctl"): (bin/name).symlink_to(stub)
    log=temp/"calls";env.update(PATH=str(bin)+":"+env["PATH"],DIALOG_LOG=str(log))
    def run(choice,confirm="Cancel"):
        log.write_text("")
        subprocess.run(["bash",str(root/"tools/ghost-power")],env=dict(env,CHOICE=choice,CONFIRM=confirm),check=True)
        return [json.loads(l) for l in log.read_text().splitlines() if not l.startswith('["rofi"')]
    for choice in ("escape","Cancel","Shutdown","Reboot","Logout","unexpected"):
        assert run(choice)==[]
    assert run("Shutdown","escape")==[]
    assert run("Shutdown","Shutdown")==[["systemctl","poweroff"]]
    assert run("Reboot","Reboot")==[["systemctl","reboot"]]
    assert run("Logout","Logout")==[["hyprctl","dispatch","hl.dsp.exit()"]]
    assert run("Suspend")==[["systemctl","suspend"]]
print("All six palettes and five dialog styles validated; power cancellation and confirmation fixtures passed.")
