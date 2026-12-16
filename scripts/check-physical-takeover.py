#!/usr/bin/env python3
"""Explicit bounded physical takeover trial; restores the installed supervisor.
No install, capture, power action or permanent native preference changes.
"""
import argparse,json,os,signal,shutil,subprocess,sys,tempfile,time
from pathlib import Path
import runpy
ROOT=Path(__file__).resolve().parents[1]
visible=runpy.run_path(str(ROOT/"scripts/check-physical-preview.py"))["visible"]
from desktop_benchmark import sample,tree_sample

def wait_for(fn,timeout=12):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        result=fn()
        if result:return result
        time.sleep(.15)
    raise RuntimeError("Physical panel transition timed out")

def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:proc.wait(timeout=5)
        except subprocess.TimeoutExpired:raise RuntimeError("Candidate supervisor did not stop cleanly")

def main(out):
    runtime=Path(os.environ["XDG_RUNTIME_DIR"]);display=os.environ["WAYLAND_DISPLAY"]
    if os.geteuid()==0 or runtime!=Path("/run/user")/str(os.getuid()) or "/" in display or not (runtime/display).is_socket():
        raise ValueError("Requires real user Wayland session")
    before=visible("waybar")
    if not before or len({r[1] for r in before})!=1 or visible("ghost-native") or visible("ghost-native-preview"):
        raise ValueError("Requires one existing Waybar process")
    installed=Path.home()/".local/bin/ghost-shell"
    installed_config=Path(os.environ.get("XDG_CONFIG_HOME") or Path.home()/".config")
    pid=before[0][1]
    proc=Path("/proc")/str(pid)
    parent=int((proc/"stat").read_text().rsplit(")",1)[1].split()[1])
    parent_proc=Path("/proc")/str(parent)
    args=(parent_proc/"cmdline").read_bytes().split(b"\0")
    env=(parent_proc/"environ").read_bytes().split(b"\0")
    if parent_proc.stat().st_uid!=os.getuid() or str(installed).encode() not in args or b"start" not in args:
        raise ValueError("Refusing to stop an unrecognized installed supervisor")
    for key in ("XDG_RUNTIME_DIR","WAYLAND_DISPLAY"):
        if (key+"="+os.environ[key]).encode() not in env:raise ValueError("Supervisor session mismatch")
    if (installed_config/"ghostos/shell-mode").read_text().strip()!="classic":
        raise ValueError("Expected classic saved mode")
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    report={"scope":"Physical session temporary native takeover and restored classic panel; no physical sleep or reboot"}
    candidate=None;retired=False;recovery=None
    with tempfile.TemporaryDirectory(prefix="ghost-takeover-") as td:
        base=Path(td);cfg=base/"config";cfg.mkdir()
        shutil.copytree(ROOT/"config/ghostos",cfg/"ghostos")
        shutil.copytree(installed_config/"waybar",cfg/"waybar")
        # Copy existing theme state; preserve the user's actual installed files.
        for name in ("active-appearance.json","active-theme"):
            src=installed_config/"ghostos"/name
            if src.is_file():shutil.copy2(src,cfg/"ghostos"/name)
        (cfg/"ghostos/shell-mode").write_text("native\n")
        (cfg/"ghostos/safe-mode").unlink(missing_ok=True)
        env=dict(os.environ,XDG_CONFIG_HOME=str(cfg),XDG_STATE_HOME=str(base/"state"),
                 XDG_CACHE_HOME=str(base/"cache"),XDG_DATA_HOME=str(base/"data"),
                 GDK_BACKEND="wayland",PATH=str(ROOT/"tools")+":"+os.environ["PATH"])
        env.pop("GHOST_NATIVE_TRACE",None)
        shell=str(ROOT/"tools/ghost-shell")
        with (out/"supervisor.log").open("wb") as log:
            try:
                # pidfd pins the specific old supervisor, avoiding PID reuse.
                fd=os.pidfd_open(parent)
                try:
                    assert visible("waybar")==before
                    assert (parent_proc/"cmdline").read_bytes().split(b"\0")==args
                    signal.pidfd_send_signal(fd,signal.SIGTERM)
                    retired=True
                finally:os.close(fd)
                wait_for(lambda:not visible("waybar"))
                candidate=subprocess.Popen([shell,"start"],env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
                mapped=wait_for(lambda:visible("ghost-native"))
                assert not visible("waybar")
                report["native_takeover"]=True
                report["geometry"]=[[w,h] for _,_,w,h in mapped]
                native=mapped[0][1]
                time.sleep(8)
                assert visible("ghost-native") and not visible("waybar")
                report["physical_panel_memory_mib"]=sample(native)[2]
                report["physical_process_tree_memory_mib"]=tree_sample(native)[2]
                # Actual installed compositor, real bus, candidate supervisor.
                subprocess.run([shell,"fallback"],env=env,check=True,timeout=5,stdout=log,stderr=log)
                wait_for(lambda:visible("waybar") and not visible("ghost-native"))
                report["explicit_fallback"]=True
                subprocess.run([shell,"persist-native"],env=env,check=True,timeout=5,stdout=log,stderr=log)
                mapped=wait_for(lambda:visible("ghost-native") and not visible("waybar") and visible("ghost-native"))
                assert (cfg/"ghostos/shell-mode").read_text().strip()=="native"
                stop(candidate);candidate=None
                wait_for(lambda:not visible("ghost-native"))
                candidate=subprocess.Popen([shell,"start"],env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
                mapped=wait_for(lambda:visible("ghost-native"))
                report["physical_supervisor_restart_preference"]=True
                fd=os.pidfd_open(mapped[0][1])
                try:signal.pidfd_send_signal(fd,signal.SIGTERM)
                finally:os.close(fd)
                wait_for(lambda:visible("waybar") and not visible("ghost-native"))
                assert (cfg/"ghostos/shell-mode").read_text().strip()=="classic"
                report["crash_fallback"]=True
            finally:
                try:
                    if candidate:stop(candidate)
                    wait_for(lambda:not visible("ghost-native") and not visible("waybar"))
                finally:
                    if retired:
                        # The original executable and config remain untouched.
                        with (out/"restore.log").open("wb") as restore:
                            recovery=subprocess.Popen([str(installed),"start"],stdout=restore,stderr=subprocess.STDOUT,start_new_session=True)
                        wait_for(lambda:visible("waybar") and not visible("ghost-native"))
                        report["installed_waybar_restored"]=True
                state=base/"state/ghostos/desktop.log"
                if state.is_file():shutil.copyfile(state,out/"candidate-desktop.log")
                (out/"result.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("output",type=Path)
    p.add_argument("--takeover",action="store_true",required=True)
    main(p.parse_args().output.resolve())
