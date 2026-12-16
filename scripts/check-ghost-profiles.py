#!/usr/bin/env python3
"""Profile validation and launch planning using mocked applications."""
from pathlib import Path
import runpy
import tempfile
from unittest.mock import patch
root=Path(__file__).resolve().parents[1]
m=runpy.run_path(str(root/"tools/ghost-profiles"))
error=m["ProfileError"]
def reject(fn,*args):
    try:fn(*args)
    except error:pass
    else:raise AssertionError("Expected rejection")
with tempfile.TemporaryDirectory() as t:
    path=Path(t)/"rituals.json"
    defaults=m["load"](path)
    assert len(defaults)==4 and not path.exists()
    profiles={"College":["terminal","browser"]}
    m["save"](path,profiles,defaults)
    assert m["load"](path)==profiles and path.stat().st_mode&0o777==0o600
    reject(m["save"],path,defaults,defaults)
    before=path.read_bytes()
    reject(m["save"],path,{"Invalid":["terminal","terminal"]},profiles)
    reject(m["save"],path,{"Invalid":["arbitrary shell command"]},profiles)
    assert path.read_bytes()==before
    m["save"](path,{},profiles)
    assert m["load"](path)=={}
    path.write_text("invalid json")
    reject(m["load"],path)
    assert path.read_text()=="invalid json"
    symlink=Path(t)/"link.json";symlink.symlink_to(path)
    reject(m["load"],symlink)
for bad in ({" ":["terminal"]},{"name":[]},{"name":["unknown"]},{"name":123}):
    reject(m["validate"],bad)
windows=[{"mapped":True,"class":"kitty","workspace":{"id":4}},
         {"mapped":True,"class":"org.kde.dolphin"},
         {"mapped":False,"class":"firefox"}]
assert m["already_open"]("terminal",windows)
assert m["already_open"]("files",windows)
assert not m["already_open"]("browser",windows)
assert m["already_open"]("eye",[{"mapped":True,"title":"GhostEye"}])
with patch("shutil.which",side_effect=lambda name:None if name=="code" else "/fixture/"+name):
    planned=m["plan"](["terminal","browser","code","shield"],windows,{"shield":95},100)
    assert planned==[("terminal","Already open"),("browser","Ready"),("code","Missing"),("shield","Recently launched")]
    with patch("subprocess.check_output",return_value='[{"mapped":true,"class":"kitty"}]'),patch("subprocess.Popen") as popen:
        pending={}
        result=m["launch"](["terminal","browser","code"],pending)
        assert result==[("terminal","Already open"),("browser","Launch requested"),("code","Missing")]
        assert popen.call_count==1 and popen.call_args.args[0]==["firefox"]
        assert m["launch"](["browser"],pending)==[("browser","Recently launched")]
        assert popen.call_count==1
    with patch("subprocess.check_output",side_effect=OSError),patch("subprocess.Popen") as popen:
        reject(m["launch"],["browser"],{})
        popen.assert_not_called()
assert 'bindcmd("CTRL + ALT + G", "ghost-profiles")' in (root/"config/hypr/hyprland.lua").read_text()
assert '("ghost-profiles",)' in (root/"tools/ghost-command").read_text()
print("GhostProfiles fixtures: defaults, editing, private atomic saves, invalid profiles, missing apps, duplicate suppression and safe launch plans passed.")
