#!/usr/bin/env python3
"""Nested graphical smoke test. No host panel signals, real disks, or root.
Run: dbus-run-session -- python -B scripts/check-desktop-runtime.py NEW_LOG_DIR
"""
import json, os, signal, shutil, socket, subprocess, sys, tempfile, time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
THEMES=('luna-drift', 'faithful-witness', 'lesser-light', 'moonlit-refuge', 'night-of-praise', 'eternal-light')

def main(out):
    out.mkdir(mode=0o700,parents=True,exist_ok=False)
    parent=Path(os.environ["XDG_RUNTIME_DIR"])/os.environ["WAYLAND_DISPLAY"]
    if os.geteuid()==0 or not parent.is_socket():
        raise ValueError("Run as ordinary user from a Wayland desktop")
    processes=[]
    with tempfile.TemporaryDirectory(prefix="gos-",dir="/tmp") as d:
        base=Path(d); rt=base/"rt";rt.mkdir(mode=0o700)
        home=base/"home";home.mkdir(); config=home/".config"
        shutil.copytree(ROOT/"config",config)
        conf=base/"hyprland.lua"
        conf.write_text('hl.monitor({output="",mode="preferred",position="auto",scale=1})\nhl.config({animations={enabled=false}})\n')
        env=dict(os.environ,HOME=str(home),XDG_RUNTIME_DIR=str(rt),XDG_CONFIG_HOME=str(config),
                 XDG_CACHE_HOME=str(base/"cache"),XDG_STATE_HOME=str(base/"state"),
                 XDG_DATA_HOME=str(base/"data"),GDK_BACKEND="wayland",WAYLAND_DISPLAY=str(parent),GHOST_NATIVE_TRACE="1",
                 PATH=str(ROOT/"tools")+":"+os.environ["PATH"])
        for key in ("HYPRLAND_INSTANCE_SIGNATURE","DISPLAY"):env.pop(key,None)
        benchmarking=os.environ.get("GHOST_BENCHMARK")=="1"
        if benchmarking:env.pop("GHOST_NATIVE_TRACE",None)
        fake_resume=os.environ.get("GHOST_TEST_RESUME")=="1"
        if fake_resume:
            # This mode deliberately substitutes an isolated bus for system services.
            env["DBUS_SYSTEM_BUS_ADDRESS"]=os.environ["DBUS_SESSION_BUS_ADDRESS"]
        def launch(name,argv):
            with (out/(name+".log")).open("wb") as f:
                p=subprocess.Popen(argv,env=env,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
            processes.append(p)
            return p
        def run(*args,timeout=12):
            return subprocess.check_output(args,env=env,stderr=subprocess.STDOUT,text=True,timeout=timeout).strip()
        def wait_for(fn,timeout=12):
            end=time.monotonic()+timeout;last=None
            while time.monotonic()<end:
                try:
                    result=fn()
                    if result:return result
                except (OSError,ValueError,subprocess.SubprocessError) as exc:last=exc
                time.sleep(.15)
            raise RuntimeError(f"Timed out: {last}")
        def stop(p):
            if p.poll() is None:os.killpg(p.pid,signal.SIGTERM)
            try:p.wait(timeout=4)
            except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait()
        def layers():
            return json.loads(run("hyprctl","-j","layers"))
        def surfaces(namespace):
            return [entry for monitor in layers().values() for level in monitor["levels"].values() for entry in level if entry.get("namespace")==namespace and entry.get("w",0)>0 and entry.get("h",0)>0]
        def shot(name):
            try:run("grim",str(out/(name+".png")))
            except (OSError,subprocess.SubprocessError) as exc:print("Screenshot unavailable:",exc,flush=True)
        try:
            compositor=launch("compositor",["Hyprland","--config",str(conf)])
            display=wait_for(lambda:next((p for p in rt.glob("wayland-*") if p.is_socket()),None))
            sig=wait_for(lambda:next((p.name for p in (rt/"hypr").glob("*") if (p/".socket.sock").is_socket()),None))
            env.update(WAYLAND_DISPLAY=display.name,HYPRLAND_INSTANCE_SIGNATURE=sig)
            monitors=wait_for(lambda:json.loads(run("hyprctl","-j","monitors")))
            print("Nested outputs:",[(m["name"],m["width"],m["height"]) for m in monitors],flush=True)
            assert not run("hyprctl","configerrors")
            if not Path("/etc/ghostos-release").is_file():
                raise RuntimeError("GhostOS release marker required for actual runtime tools")
            (config/"ghostos/wallpaper-transition").write_text("off\n")
            shell=str(ROOT/"tools/ghost-shell")
            supervisor=launch("supervisor",[shell,"start"])
            wait_for(lambda:surfaces("waybar"))
            def panel_pid(namespace):
                mapped=surfaces(namespace)
                return mapped[0]["pid"] if mapped else None
            if os.environ.get("GHOST_TEST_WALLPAPER_MOTION")=="1":
                # Test real theme transactions and awww in the disposable session.
                prefs=config/"ghostos"
                for name,value in (("performance-mode","balanced"),("phantom-motion","auto"),("wallpaper-transition","eclipse")):
                    (prefs/name).write_text(value+"\n")
                def switch(theme):
                    run(str(ROOT/"tools/ghost-theme"),theme,timeout=20)
                    expected=str(ROOT/"branding/wallpapers/concepts"/(theme+".png"))
                    wait_for(lambda:expected in run("awww","query"),timeout=12)
                    assert (prefs/"active-theme").read_text().strip()==theme
                    assert json.loads((prefs/"active-appearance.json").read_text())["key"]==theme
                switch("luna-drift")
                switch("faithful-witness")
                state=next(rt.glob("ghost-wallpaper-effect-*"))
                assert state.read_text().strip()=="eclipse"
                (prefs/"performance-mode").write_text("lightweight\n")
                switch("lesser-light")
                assert state.read_text().strip()=="eclipse"
                (prefs/"phantom-motion").write_text("on\n")
                (prefs/"wallpaper-transition").write_text("mist\n")
                switch("moonlit-refuge")
                assert state.read_text().strip()=="mist"
                (prefs/"phantom-motion").write_text("off\n")
                switch("night-of-praise")
                assert state.read_text().strip()=="mist"
                print("PASS real theme transactions, eclipse reveal, lightweight and explicit motion policy",flush=True)
                return
            if os.environ.get("GHOST_TEST_RUST")=="1":
                env["GHOST_RUST_TRACE"]="1"
                env["GHOST_RUST_TEST"]="1"
                import importlib.util
                spec=importlib.util.spec_from_file_location("rust_desktop",ROOT/"scripts/check-rust-desktop.py")
                rust=importlib.util.module_from_spec(spec);spec.loader.exec_module(rust)
                rust.qualify(ROOT,out,run,launch,stop,wait_for,surfaces,monitors,shot,supervisor,shell,config)
                return
            if benchmarking:
                run(str(ROOT/"tools/ghost-theme"),"luna-drift",timeout=20)
                from desktop_benchmark import benchmark
                benchmark(shell,run,panel_pid,wait_for,out,surfaces)
                return
            bar_pid=panel_pid("waybar")
            run(shell,"start")
            assert panel_pid("waybar")==bar_pid
            print("PASS actual Waybar supervisor singleton",flush=True)
            side=launch("sidebar",[sys.executable,"-B",str(config/"ghostos/sidebar.py"),"serve"])
            def sidebar(action):
                with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
                    client.settimeout(2);client.connect(str(rt/("ghost-sidebar-"+display.name+".sock")))
                    client.sendall(action.encode()+b"\n");client.shutdown(socket.SHUT_WR)
                    return client.recv(4096).decode().strip()
            wait_for(lambda:json.loads(sidebar("state")))
            for theme in (("luna-drift",) if os.environ.get("GHOST_TEST_INPUT")=="1" else THEMES):
                run(str(ROOT/"tools/ghost-theme"),theme,timeout=20)
                original=str(ROOT/"branding/wallpapers/concepts"/(theme+".png"))
                wait_for(lambda:original in run("awww","query"))
                time.sleep(.25)
                mapped=wait_for(lambda:surfaces("waybar"))
                assert supervisor.poll() is None
                assert all(s["w"]<=max(m["width"] for m in monitors) for s in mapped),mapped
                wait_for(lambda:json.loads(sidebar("state"))["theme"]==json.loads((config/"ghostos/active-appearance.json").read_text())["label"])
                shot(theme)
                print("PASS real Waybar, original wallpaper, sidebar theme:",theme,[(s["w"],s["h"]) for s in mapped],flush=True)
            if os.environ.get("GHOST_TEST_INPUT")!="1":
                for i in range(50):
                    assert sidebar("reveal")=="ok"
                    wait_for(lambda:json.loads(sidebar("state"))["revealed"] and surfaces("ghost-sidebar"))
                    assert sidebar("hide")=="ok"
                    wait_for(lambda:not json.loads(sidebar("state"))["revealed"] and not surfaces("ghost-sidebar"))
                print("PASS 50 sidebar IPC reveal/hide cycles",flush=True)
            else:
                stop(side)  # Isolate pointer gesture tests from the hover edge.
            # Check real supervised restart and native takeover on this isolated session.
            old=panel_pid("waybar")
            run(shell,"restart")
            wait_for(lambda:panel_pid("waybar") and panel_pid("waybar")!=old)
            print("PASS actual Waybar restart",flush=True)
            idle_fixture=launch("wayland-idle-fixture",[sys.executable,"-B",str(ROOT/"scripts/check-native-wayland-idle.py")])
            assert idle_fixture.wait(timeout=20)==0,(out/"wayland-idle-fixture.log").read_text()
            print((out/"wayland-idle-fixture.log").read_text(),flush=True)
            run(shell,"native")
            mapped=wait_for(lambda:surfaces("ghost-native"))
            assert not surfaces("waybar")
            statefile=base/"state/ghostos/desktop.log"
            def trace_rows(prefix):
                return [json.loads(line.split(" ",1)[1]) for line in statefile.read_text().splitlines() if line.startswith(prefix+" ")]
            assert not trace_rows("GHOST_NATIVE_LAZY"),"Secondary popovers created before use"
            print("PASS no secondary popovers allocated at startup",flush=True)
            wait_for(lambda: any(r["owned"] for r in trace_rows("GHOST_NATIVE_TRAY")))
            fixture=launch("tray-fixture",[sys.executable,"-B",str(ROOT/"scripts/check-native-tray.py"),"--item"])
            wait_for(lambda: any(r["count"]==1 for r in trace_rows("GHOST_NATIVE_TRAY")))
            stop(fixture)
            wait_for(lambda: trace_rows("GHOST_NATIVE_TRAY")[-1]["count"]==0)
            print("PASS native tray item registration and disappearance",flush=True)
            menu_fixture=launch("menu-fixture",[sys.executable,"-B",str(ROOT/"scripts/check-native-menu.py")])
            assert menu_fixture.wait(timeout=15)==0,(out/"menu-fixture.log").read_text()
            print("PASS GTK DBusMenu layout and remote action fixture",flush=True)
            media_fixture=launch("media-fixture",[sys.executable,"-B",str(ROOT/"scripts/check-native-media.py"),"--serve"])
            wait_for(lambda:"Ready" in (out/"media-fixture.log").read_text())
            # Private D-Bus session: notify only the disposable Dunst instance.
            run("notify-send","Ghost fixture","Disposable native notification")
            run("dunstctl","close")
            wait_for(lambda: any(v["media"] and v["notices"] is not None and v["notices"]>=1 for v in trace_rows("GHOST_NATIVE_SERVICES")),timeout=35)
            print("PASS native MPRIS and notification history delivered",flush=True)
            stop(media_fixture)
            app=launch("window-fixture",["kitty","--config","NONE","--title","GhostRuntimeFixture","/usr/bin/sleep","60"])
            def mapped_app():
                return next((r for r in json.loads(run("hyprctl","-j","clients")) if r.get("title")=="GhostRuntimeFixture" and r.get("mapped")),None)
            window=wait_for(mapped_app)
            wait_for(lambda: any(r["count"]==1 for r in trace_rows("GHOST_NATIVE_APPS")))
            run("hyprctl","eval",f'local w=hl.get_window("address:{window["address"]}"); if w then hl.dispatch(hl.dsp.focus({{window=w}})) end')
            assert json.loads(run("hyprctl","-j","activewindow"))["address"]==window["address"]
            if os.environ.get("GHOST_TEST_INPUT")=="1":
                panel=surfaces("ghost-native")[0];width,height=monitors[0]["width"],monitors[0]["height"]
                def center(rect):
                    x,y,w,h=rect
                    return ["move",panel["x"]+x+w//2,panel["y"]+y+h//2,width,height]
                def input_events(*actions):
                    return run(sys.executable,"-B",str(ROOT/"scripts/nested_input.py"),json.dumps(actions),timeout=12)
                def layout():return trace_rows("GHOST_NATIVE_LAYOUT")[-1]
                initial=wait_for(lambda: (v:=layout()) and v["apps"] and v)
                input_events(center(initial["clock"]),["button",1],["button",0])
                wait_for(lambda:any(r["kind"]=="calendar" for r in trace_rows("GHOST_NATIVE_LAZY")))
                input_events(["key",1])
                input_events(center(initial["quick"]),["button",1],["button",0])
                wait_for(lambda:any(r["kind"]=="quick" for r in trace_rows("GHOST_NATIVE_LAZY")))
                wait_for(lambda:layout()["quick_open"])
                shot("lazy-quick-controls")
                input_events(["key",1])
                wait_for(lambda:not layout()["quick_open"])
                input_events(center(initial["quick"]),["button",1],["button",0])
                time.sleep(.5)
                assert sum(r["kind"]=="quick" for r in trace_rows("GHOST_NATIVE_LAZY"))==1
                input_events(["key",1])
                wait_for(lambda:not layout()["quick_open"])
                print("PASS first-use calendar and quick controls, reopen without recreation",flush=True)
                print("Click target",center(initial["apps"]),flush=True)
                print(input_events(center(initial["apps"]),["button",1],["button",0]),flush=True)
                print("Nested cursor:",run("hyprctl","cursorpos"),flush=True)
                shot("after-click")
                opened=wait_for(lambda:(v:=layout()) and v["menu"] and v["drag"] and v["drag"][0] and v["drop"]["8"] and v)
                assert sum(r["kind"]=="apps" for r in trace_rows("GHOST_NATIVE_LAZY"))==1
                shot("workspace-popover")
                print("Nested input layout:",opened,flush=True)
                # Tab moves keyboard focus within the real GTK popover; Escape dismisses it.
                before=len(trace_rows("GHOST_NATIVE_FOCUS"))
                input_events(["key",15])
                wait_for(lambda:len(trace_rows("GHOST_NATIVE_FOCUS"))>before)
                input_events(["key",1])
                wait_for(lambda:not layout()["menu"])
                print("PASS actual keyboard Tab focus and Escape dismissal",flush=True)
                input_events(center(initial["apps"]),["button",1],["button",0])
                opened=wait_for(lambda:(v:=layout()) and v["menu"] and v["drag"] and v["drag"][0] and v["drop"]["8"] and v)
                a=center(opened["drag"][0]);b=center(opened["drop"]["8"])
                mid=["move",(a[1]+b[1])//2,(a[2]+b[2])//2,width,height]
                input_events(a,["button",1],mid,b,["button",0])
                wait_for(lambda:next((r for r in json.loads(run("hyprctl","-j","clients")) if r.get("address")==window["address"] and r.get("workspace",{}).get("id")==8),None))
                print("PASS end-to-end GTK drag and drop moved real window",flush=True)
            # Execute the same validated command used by the native Move-to selector.
            sys.path.insert(0,str(ROOT/"config/ghostos"))
            from native_services import move_window
            run(*move_window(window["address"],8))
            wait_for(lambda:next((r for r in json.loads(run("hyprctl","-j","clients")) if r.get("address")==window["address"] and r.get("workspace",{}).get("id")==8),None))
            print("PASS native workspace move command on real disposable window",flush=True)
            stop(app)
            wait_for(lambda: trace_rows("GHOST_NATIVE_APPS")[-1]["count"]==0)
            print("PASS running-window indicator, focus and removal",flush=True)
            print("Native layer geometry:",mapped,flush=True)
            shot("native-panel")
            assert all(s["w"]<=max(m["width"] for m in monitors) for s in mapped),mapped
            # Add a virtual output only to the nested compositor, not the host.
            run("hyprctl","output","create","headless")
            second=wait_for(lambda:[m for m in json.loads(run("hyprctl","-j","monitors")) if m["name"] not in {old["name"] for old in monitors}])
            wait_for(lambda:len(surfaces("ghost-native"))>=2)
            print("PASS native panel added on second virtual output:",second[0]["name"],flush=True)
            statefile=base/"state/ghostos/desktop.log"
            def monitor_trace():
                data={}
                for line in statefile.read_text().splitlines():
                    if line.startswith("GHOST_NATIVE_WORKSPACE "):
                        row=json.loads(line.split(" ",1)[1]);data[row["monitor"]]=row
                return data
            def matching_workspaces():
                actual=json.loads(run("hyprctl","-j","monitors"));trace=monitor_trace()
                expected={m["name"]:m["activeWorkspace"]["id"] for m in actual}
                return expected if len(set(expected.values()))>=2 and all(trace.get(k,{}).get("active")==v for k,v in expected.items()) else None
            expected=wait_for(matching_workspaces)
            def telemetry_trace():
                for line in reversed(statefile.read_text().splitlines()):
                    if line.startswith("GHOST_NATIVE_TELEMETRY "):
                        row=json.loads(line.split(" ",1)[1])
                        if set(row)=={"battery_label","battery","audio","microphone","network","brightness","bluetooth","memory","cpu","temperature"} and all(isinstance(v,str) and v for v in row.values()):
                            return row
            data=wait_for(lambda: (v:=telemetry_trace()) and v["cpu"]!="Unavailable" and v,timeout=25)
            print("PASS native background telemetry delivered:",data,flush=True)
            services=wait_for(lambda: (r:=trace_rows("GHOST_NATIVE_SERVICES")) and any(v["notices"] is not None for v in r) and r[-1],timeout=30)
            print("PASS native desktop service snapshot delivered:",services,flush=True)
            if fake_resume:
                fake=launch("resume-fixture",[sys.executable,"-B",str(ROOT/"scripts/check-native-tray.py"),"--resume"])
                assert fake.wait(timeout=12)==0
                wait_for(lambda:statefile.read_text().splitlines().count("GHOST_NATIVE_RESUME")>=5)
                print("PASS five simulated logind resume signals refreshed native state",flush=True)
            print("PASS monitor-local active workspace markers:",expected,flush=True)
            run("hyprctl","dispatch",'hl.dsp.focus({ workspace = "9" })')
            changed=wait_for(lambda: (v:=matching_workspaces()) and v!=expected and 9 in v.values() and v)
            print("PASS live workspace event updates:",changed,flush=True)
            run("hyprctl","output","remove",second[0]["name"])
            wait_for(lambda:len(surfaces("ghost-native"))==1)
            print("PASS native panel removed with virtual output",flush=True)
            run(shell,"persist-native")
            wait_for(lambda:(config/"ghostos/shell-mode").read_text().strip()=="native" and surfaces("ghost-native"))
            stop(supervisor)
            wait_for(lambda:not surfaces("ghost-native"))
            supervisor=launch("supervisor-persisted",[shell,"start"])
            wait_for(lambda:surfaces("ghost-native"))
            print("PASS saved native preference restored after supervisor restart",flush=True)
            run(shell,"fallback")
            wait_for(lambda:surfaces("waybar") and not surfaces("ghost-native"))
            assert (config/"ghostos/shell-mode").read_text().strip()=="classic"
            assert (config/"ghostos/safe-mode").exists()
            print("PASS actual native-to-Waybar fallback",flush=True)
            run(shell,"native")
            native=wait_for(lambda:panel_pid("ghost-native"))
            # The PID comes only from this nested compositor's mapped surface.
            os.kill(native,signal.SIGTERM)
            wait_for(lambda:surfaces("waybar") and not surfaces("ghost-native"))
            print("PASS actual native process termination recovers Waybar",flush=True)
        finally:
            # Stop only our launched child groups, plus detached session-matching helpers.
            for p in reversed(processes):stop(p)
            if env.get("WAYLAND_DISPLAY")!=str(parent):
                subprocess.run(["bash","-c",'source "$1"; for name in awww-daemon swaybg hyprpaper dunst waybar; do ghost_session_signal "$name" TERM; done',"bash",str(ROOT/"config/ghostos/session-process.sh")],env=env,timeout=8,check=False)
            state=base/"state/ghostos/desktop.log"
            if state.is_file():shutil.copyfile(state,out/"desktop-supervisor.log")

if __name__=="__main__":
    if len(sys.argv)!=2:raise SystemExit(__doc__)
    main(Path(sys.argv[1]).resolve())
