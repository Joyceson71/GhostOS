#!/usr/bin/env python3
"""Offline security dashboard fixtures: findings are not reachability claims."""
from pathlib import Path
import json
import runpy
from unittest.mock import patch
root=Path(__file__).resolve().parents[1]
m=runpy.run_path(str(root/"tools/ghost-shield"))
rows=m["parse_listeners"]('''tcp LISTEN 0 128 127.0.0.1:22 0.0.0.0:* users:(("ssh",pid=42,fd=3))
tcp LISTEN 0 128 [::]:443 [::]:*
udp UNCONN 0 0 192.0.2.10:5353 0.0.0.0:*
tcp ESTAB 0 0 127.0.0.1:4000 127.0.0.1:22
''')
assert len(rows)==3
assert rows[0]==("TCP","127.0.0.1:22","Loopback","ssh (42)")
assert rows[1][2]=="Wildcard bind" and rows[1][3]=="Unknown"
assert rows[2][2]=="Non-loopback bind"
assert m["scope"]("[::ffff:127.0.0.1]:22")=="Loopback"
assert m["scope"]("*:53")=="Wildcard bind"
assert m["scope"]("invalid")=="Unknown"
events=[{"_COMM":"sshd","MESSAGE":"Failed password for example from 192.0.2.10","__REALTIME_TIMESTAMP":"1700000000000000"},
        {"_COMM":"sudo","MESSAGE":"authentication failure","__REALTIME_TIMESTAMP":"1700000000000000"},
        {"_COMM":"sudo","MESSAGE":"session opened"},
        {"_COMM":"other","MESSAGE":"Failed password"}]
parsed=m["parse_auth"]("\n".join(map(json.dumps,events)))
assert len(parsed)==2 and parsed[0][1]=="sshd"
assert "192.0.2.10" not in str(parsed) and "example" not in str(parsed)
assert m["checks"](None)[0][0]=="UNKNOWN"
assert all(row[2]=="unknown" for row in m["service_info"](None))
report={"kernel":{"key":{"status":"PASS","value":1}},"permissions":{},"signatures":{},"repository_query_ok":False}
assert [r[0] for r in m["checks"](report)]==["PASS","UNKNOWN"]
with patch("subprocess.run",side_effect=PermissionError):
    assert m["nft_summary"]()[0]=="UNKNOWN"
    assert m["journal"]()[0] is None
# Check effective running resolver policy, never trigger D-Bus service activation.
for code,out,expected in ((0,'s "no"',"PASS"),(0,'s "yes"',"REVIEW"),
                          (0,'s "resolve"',"REVIEW"),(0,'s "unexpected"',"UNKNOWN"),
                          (1,"","UNKNOWN")):
    with patch.dict(m["resolver_check"].__globals__,{"run":lambda args:(code,out,"")}):
        assert m["resolver_check"]()[0]==expected
with patch.dict(m["resolver_check"].__globals__,{"run":lambda args:(
        0,'s "no"', "") if "--auto-start=no" in args else (1,"","")}):
    assert m["resolver_check"]()[0]=="PASS"
assert 'bindcmd("CTRL + ALT + S", "ghost-shield")' in (root/"config/hypr/hyprland.lua").read_text()
assert 'cmd: ["ghost-shield"]' in (root/"config/quickshell/ghostos/shell.qml").read_text()
bar=json.loads((root/"config/waybar/config.jsonc").read_text())
assert bar["custom/shield"]["on-click"]=="ghost-shield"
assert "custom/shield" in bar["group/presence"]["modules"]
print("GhostShield fixtures passed: IPv4/IPv6 bind scope, failure redaction, incomplete evidence, integration.")

assert m["service_info"](None,(0,"LoadState=loaded\nActiveState=active\nUnitFileState=enabled",""))[-1]==("ghostos-firewall.service","loaded","active","enabled")
with patch.dict(m["nft_summary"].__globals__,{"run":lambda args:(0,json.dumps({"nftables":[{"chain":{"family":"inet","table":"ghostos_host","name":"input","hook":"input","policy":"drop"}}]}),"")}):
    assert "GhostOS input policy: drop" in m["nft_summary"]()[1]
