#!/usr/bin/env python3
"""Read-only physical desktop evidence. Does not record media or suspend/reboot."""
import argparse,hashlib,json,os,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def read(path):
    try:return Path(path).read_text().strip()
    except OSError:return None

def digest(path):
    try:return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:return None

def graph_evidence(rows):
    nodes={r["id"]:r.get("info",{}) for r in rows if isinstance(r,dict) and type(r.get("id")) is int and r.get("type")=="PipeWire:Interface:Node"}
    ports={r["id"]:r.get("info",{}).get("props",{}) for r in rows if isinstance(r,dict) and type(r.get("id")) is int and r.get("type")=="PipeWire:Interface:Port"}
    active=0
    for row in rows:
        if not isinstance(row,dict) or row.get("type")!="PipeWire:Interface:Link":continue
        i=row.get("info",{});source=nodes.get(i.get("output-node-id"),{});sink=nodes.get(i.get("input-node-id"),{})
        p=source.get("props",{});q=sink.get("props",{});port=ports.get(i.get("output-port-id"))
        if (i.get("state")=="active" and source.get("state")==sink.get("state")=="running"
            and p.get("media.class")=="Audio/Source" and p.get("device.api")=="alsa" and "device.id" in p
            and q.get("media.class")=="Stream/Input/Audio" and port is not None and port.get("port.monitor") not in (True,"true")):
            active+=1
    return {"alsa_capture_links_observed":active}

def snapshot():
    cfg=Path(os.environ.get("XDG_CONFIG_HOME") or Path.home()/".config")/"ghostos"
    required=("native-shell.py","native_state.py","native_services.py","native_tray.py","native_wayland.py","native_idle.py")
    exact=all((h:=digest(ROOT/"config/ghostos"/name)) and h==digest(cfg/name) for name in required)
    try:
        layers=json.loads(subprocess.check_output(["hyprctl","-j","layers"],text=True,timeout=3,stderr=subprocess.DEVNULL))
        native=any(s.get("namespace")=="ghost-native" and s.get("w",0)>0 for m in layers.values() for level in m["levels"].values() for s in level)
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError):native=False
    evidence={"alsa_capture_links_observed":None}
    try:
        rows=json.loads(subprocess.check_output(["pw-dump"],text=True,timeout=3,stderr=subprocess.DEVNULL))
        if isinstance(rows,list):evidence=graph_evidence(rows)
    except (OSError,ValueError,TypeError,subprocess.SubprocessError):pass
    return {"boot_id":read("/proc/sys/kernel/random/boot_id"),"boottime":time.clock_gettime(time.CLOCK_BOOTTIME),
            "monotonic":time.monotonic(),"theme":read(cfg/"active-theme"),"saved_mode":read(cfg/"shell-mode"),
            "candidate_files_match":bool(exact),"native_panel_mapped":native,
            "video_nodes":len(list(Path("/sys/class/video4linux").glob("video*"))),**evidence}

def compare(before,after,kind):
    same_boot=bool(before.get("boot_id")) and before.get("boot_id")==after.get("boot_id")
    if kind=="resume":
        delta=(after["boottime"]-after["monotonic"])-(before["boottime"]-before["monotonic"])
        event=same_boot and delta>1
    else:event=bool(before.get("boot_id") and after.get("boot_id") and not same_boot)
    shell=all(v.get("candidate_files_match") and v.get("native_panel_mapped") and v.get("saved_mode")=="native" for v in (before,after))
    theme=bool(before.get("theme")) and before.get("theme")==after.get("theme")
    return {"event_observed":event,"candidate_native_shell_present_before_and_after":shell,
            "theme_preserved":theme,"checkpoint_pass":bool(event and shell and theme),
            "note":"Checkpoint only; interactive device, display, tray and control checks still required."}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--before",type=Path);p.add_argument("--kind",choices=("resume","reboot"))
    args=p.parse_args()
    current=snapshot()
    if args.before:
        if not args.kind:p.error("--before requires --kind")
        print(json.dumps(compare(json.loads(args.before.read_text()),current,args.kind),indent=2))
    else:print(json.dumps(current,indent=2))
