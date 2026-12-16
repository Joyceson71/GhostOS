#!/usr/bin/env python3
"""Opt-in temporary native preview on the physical Wayland output.

Does not install, replace Waybar, change saved preferences, record media,
capture screenshots, or change power settings. A short overlay is visible.
"""
import argparse,json,os,signal,shutil,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def layers():
    rows=json.loads(subprocess.check_output(["hyprctl","-j","layers"],timeout=3,text=True))
    return [(monitor,entry) for monitor,value in rows.items() for level in value["levels"].values() for entry in level]

def visible(name):
    return [(m,int(r["pid"]),r["w"],r["h"]) for m,r in layers() if r.get("namespace")==name and r["w"]>0 and r["h"]>0]

def main(out,rust=False):
    namespace="ghost-rust-preview" if rust else "ghost-native-preview"
    if os.geteuid()==0:raise ValueError("Run as session user")
    runtime=Path(os.environ["XDG_RUNTIME_DIR"]);display=os.environ["WAYLAND_DISPLAY"]
    if runtime.parent!=Path("/run/user") or runtime.name!=str(os.getuid()) or "/" in display or not (runtime/display).is_socket():
        raise ValueError("Requires actual user Wayland session")
    before=visible("waybar")
    if not before or any(visible(name) for name in ("ghost-native","ghost-native-preview","ghost-rust-native","ghost-rust-preview")):
        raise ValueError("Requires existing Waybar with no native preview or takeover")
    monitors=json.loads(subprocess.check_output(["hyprctl","-j","monitors"],text=True,timeout=3))
    widths={m["name"]:round((m["height"] if m["transform"]%2 else m["width"])/m["scale"]) for m in monitors}
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="ghost-physical-preview-") as tmp:
        base=Path(tmp);cfg=base/"config";cfg.mkdir()
        shutil.copytree(ROOT/"config/ghostos",cfg/"ghostos")
        env=dict(os.environ,XDG_CONFIG_HOME=str(cfg),XDG_CACHE_HOME=str(base/"cache"),
            XDG_STATE_HOME=str(base/"state"),XDG_DATA_HOME=str(base/"data"),GDK_BACKEND="wayland",
            GHOST_NATIVE_TRACE="1")
        argv=[str(ROOT/"build/rust-shell/release/ghostshell-rust")] if rust else [sys.executable,"-B",str(cfg/"ghostos/native-shell.py")]
        if rust and not Path(argv[0]).is_file():raise ValueError("Build Rust prototype first")
        with (out/"preview.log").open("wb") as log:
            proc=subprocess.Popen(["dbus-run-session","--",*argv],
                                  env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            try:
                end=time.monotonic()+10;preview=[]
                while time.monotonic()<end and proc.poll() is None:
                    preview=visible(namespace)
                    if preview and {r[0] for r in preview}==set(widths):break
                    time.sleep(.15)
                assert preview and {r[0] for r in preview}==set(widths),"Preview did not map on physical outputs"
                assert all(w<=widths[m] for m,_,w,_ in preview),"Panel overflow"
                assert visible("waybar")==before and not visible("ghost-native"),"Unexpected panel replacement"
                time.sleep(1)
                assert visible("waybar")==before
                report={"backend":"rust" if rust else "python","physical_outputs":len(widths),"preview_geometry":[{"width":w,"height":h} for _,_,w,h in preview],
                        "waybar_unchanged":True,"scope":"Nonexclusive preview only; no interaction, suspend, reboot or native takeover"}
            finally:
                # Signal only preview processes discovered on their own namespace and
                # created process group. Then shut down our private D-Bus session.
                try:
                    for _,pid,_,_ in visible(namespace):
                        if os.getpgid(pid)==proc.pid:os.kill(pid,signal.SIGTERM)
                except (OSError,subprocess.SubprocessError):pass
                try:proc.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    if proc.poll() is None:os.killpg(proc.pid,signal.SIGTERM)
                    try:proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:os.killpg(proc.pid,signal.SIGKILL);proc.wait()
        end=time.monotonic()+5
        while visible(namespace) and time.monotonic()<end:time.sleep(.1)
        assert not visible(namespace) and visible("waybar")==before
        report["preview_cleanup"]=True
        (out/"result.json").write_text(json.dumps(report,indent=2)+"\n")
        print(json.dumps(report,indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("output",type=Path)
    p.add_argument("--preview",action="store_true",required=True,help="Authorize brief nonexclusive preview")
    p.add_argument("--rust",action="store_true",help="Use the locally built Rust core")
    args=p.parse_args();main(args.output.resolve(),args.rust)
