"""Qualification for the compiled Rust panel; invoked only inside nested harness."""
import json,os,statistics,time
from pathlib import Path
from desktop_benchmark import sample,tree_sample

def qualify(root,out,run,launch,stop,wait_for,surfaces,monitors,shot,supervisor,shell,config):
    binary=root/"build/rust-shell/release/ghostshell-rust"
    assert binary.is_file(),"Build Rust panel first"
    stop(supervisor)
    wait_for(lambda:not surfaces("waybar"))
    # Only change preferences inside the disposable nested config.
    motion_dir=config/"ghostos"
    for name,value in (("performance-mode","balanced"),("performance-effective","balanced"),("phantom-motion","auto")):
        (motion_dir/name).write_text(value+"\n")
    begin=time.monotonic()
    proc=launch("rust-panel",[str(binary),"--native"])
    try:
        mapped=wait_for(lambda:surfaces("ghost-rust-native"))
        assert proc.poll() is None and all(r["pid"]==proc.pid for r in mapped)
        startup=time.monotonic()-begin
        assert all(r["w"]<=max(m["width"] for m in monitors) for r in mapped)
        print("PASS Rust native Wayland surface:",[(r["w"],r["h"]) for r in mapped],flush=True)
        log=out/"rust-panel.log"
        def states():
            result={}
            for line in log.read_text().splitlines():
                if line.startswith("RUST_WORKSPACE "):
                    _,name,active,count=line.split()
                    result[name]=(int(active),int(count))
            return result
        def matched():
            state=states()
            actual=json.loads(run("hyprctl","-j","monitors"))
            expected={m["name"]:m["activeWorkspace"]["id"] for m in actual}
            return expected if all(state.get(k,(-1,-1))[0]==v for k,v in expected.items()) else None
        first=wait_for(matched);print("PASS Rust initial workspace state:",first,flush=True)
        shot("rust-panel")
        rows=[];hz=os.sysconf("SC_CLK_TCK")
        def bench(count,startup):
            time.sleep(5)
            stamp,initial,_=sample(proc.pid);_,tree_start,_=tree_sample(proc.pid);start=time.monotonic()
            rss=[];pss=[];tree_pss=[]
            for _ in range(25):
                time.sleep(1)
                current,ticks,mem=sample(proc.pid);_,tree_ticks,tree=tree_sample(proc.pid)
                assert current==stamp and proc.poll() is None
                rss.append(mem["Rss"]);pss.append(mem["Pss"]);tree_pss.append(tree["Pss"])
            elapsed=time.monotonic()-start
            row={"outputs":count,"seconds":round(elapsed,2),"startup_or_hotplug_seconds":round(startup,3),
                 "cpu_one_core_pct":round(100*(ticks-initial)/hz/elapsed,3),
                 "tree_cpu_one_core_pct":round(100*(tree_ticks-tree_start)/hz/elapsed,3),
                 "rss_mib_median":round(statistics.median(rss),2),"pss_mib_median":round(statistics.median(pss),2),
                 "tree_pss_mib_median":round(statistics.median(tree_pss),2)}
            rows.append(row);print("RUST_BENCH "+json.dumps(row),flush=True)
            (out/"benchmark.json").write_text(json.dumps({"scope":"Rust core + telemetry, PipeWire worker, StatusNotifier watcher, lazy quick settings, calendar and history; not full Python parity. Single output before first menu use; dual output after use. Private nested services, 5s warmup, 25 samples.","trials":rows},indent=2)+"\n")
        assert "RUST_CALENDAR_CREATED" not in log.read_text()
        print(run("/usr/bin/python","-B",str(root/"scripts/check-rust-tray.py"),str(log),timeout=25),flush=True)
        if os.environ.get("GHOST_RUST_SKIP_BENCHMARK")!="1":bench(1,startup)
        assert "RUST_QUICK_CREATED" not in log.read_text()
        wait_for(lambda:"RUST_METRICS " in log.read_text())
        fixture=launch("rust-media-fixture",["/usr/bin/python","-B",str(root/"scripts/check-native-media.py"),"--serve"])
        wait_for(lambda:"Ready" in (out/"rust-media-fixture.log").read_text())
        def rect(prefix):
            for line in reversed(log.read_text().splitlines()):
                if line.startswith(prefix+" "):return list(map(int,line.split()[1:]))
        panel=mapped[0];width,height=monitors[0]["width"],monitors[0]["height"]
        def click(r):
            x,y,w,h=r
            return run("/usr/bin/python","-B",str(root/"scripts/nested_input.py"),
                       json.dumps([["move",panel["x"]+x+w//2,panel["y"]+y+h//2,width,height],["button",1],["button",0]]),timeout=12)
        click(wait_for(lambda:rect("RUST_CALENDAR_RECT")))
        wait_for(lambda:"RUST_CALENDAR_OPEN" in log.read_text())
        run("/usr/bin/python","-B",str(root/"scripts/nested_input.py"),json.dumps([["key",1]]),timeout=12)
        click(wait_for(lambda:rect("RUST_CALENDAR_RECT")))
        wait_for(lambda:log.read_text().splitlines().count("RUST_CALENDAR_OPEN")>=2)
        assert log.read_text().splitlines().count("RUST_CALENDAR_CREATED")==1
        run("/usr/bin/python","-B",str(root/"scripts/nested_input.py"),json.dumps([["key",1]]),timeout=12)
        print("PASS Rust calendar first use and reuse",flush=True)
        run("notify-send","Rust fixture","Disposable notification history")
        run("dunstctl","close")
        click(wait_for(lambda:rect("RUST_MENU_RECT")))
        wait_for(lambda:"RUST_QUICK_OPEN" in log.read_text())
        wait_for(lambda:any("Playing · Ghost fixture" in l for l in log.read_text().splitlines() if l.startswith("RUST_DETAILS ")),timeout=30)
        wait_for(lambda:any(int(l.split()[1])>=1 for l in log.read_text().splitlines() if l.startswith("RUST_NOTICES ")),timeout=25)
        print("PASS Rust native notification history delivered",flush=True)
        shot("rust-quick-settings")
        click(wait_for(lambda:rect("RUST_MEDIA_RECT")))
        wait_for(lambda:run("playerctl","-p","GhostFixture","status")=="Paused")
        print("PASS Rust lazy quick settings and real MPRIS play/pause",flush=True)
        run("/usr/bin/python","-B",str(root/"scripts/nested_input.py"),json.dumps([["key",1]]),timeout=12)
        click(wait_for(lambda:rect("RUST_MENU_RECT")))
        wait_for(lambda:log.read_text().splitlines().count("RUST_QUICK_OPEN")>=2)
        assert log.read_text().splitlines().count("RUST_QUICK_CREATED")==1
        run("/usr/bin/python","-B",str(root/"scripts/nested_input.py"),json.dumps([["key",1]]),timeout=12)
        stop(fixture)
        print("PASS Rust quick settings reuse",flush=True)
        run("hyprctl","dispatch",'hl.dsp.focus({ workspace = "9" })')
        changed=wait_for(lambda:(v:=matched()) and v!=first and 9 in v.values() and v)
        print("PASS Rust workspace event updates:",changed,flush=True)
        # Actual disposable app must change the monitor-local window count.
        app=launch("rust-window-fixture",["kitty","--config","NONE","--title","RustShellFixture","/usr/bin/sleep","60"])
        wait_for(lambda:any(count>=1 for _,count in states().values()))
        print("PASS Rust running-window count",flush=True)
        stop(app);wait_for(lambda:states() and all(count==0 for _,count in states().values()))
        original={m["name"] for m in json.loads(run("hyprctl","-j","monitors"))}
        t0=time.monotonic();run("hyprctl","output","create","headless")
        second=wait_for(lambda:[m["name"] for m in json.loads(run("hyprctl","-j","monitors")) if m["name"] not in original])
        wait_for(lambda:len(surfaces("ghost-rust-native"))==2);hotplug=time.monotonic()-t0
        two=wait_for(lambda:(v:=matched()) and len(v)==2 and v)
        print("PASS Rust monitor hotplug and independent state:",two,flush=True)
        if os.environ.get("GHOST_RUST_SKIP_BENCHMARK")!="1":bench(2,hotplug)
        run("hyprctl","output","remove",second[0])
        wait_for(lambda:len(surfaces("ghost-rust-native"))==1)
        print("PASS Rust output removal",flush=True)
        theme=config/"ghostos/active-appearance.json"
        data=json.loads(theme.read_text());data["accent"]="#123456";theme.write_text(json.dumps(data))
        wait_for(lambda:"RUST_STYLE #123456" in log.read_text(),timeout=12)
        print("PASS Rust theme refresh",flush=True)
        def motion_is(expected):
            rows=[line for line in log.read_text().splitlines() if line.startswith("RUST_MOTION ")]
            return rows and rows[-1]==expected
        wait_for(lambda:motion_is("RUST_MOTION 150 1"))
        (motion_dir/"performance-mode").write_text("lightweight\n")
        wait_for(lambda:motion_is("RUST_MOTION 0 0"),timeout=12)
        (motion_dir/"phantom-motion").write_text("on\n")
        wait_for(lambda:motion_is("RUST_MOTION 108 1"),timeout=12)
        (motion_dir/"phantom-motion").write_text("off\n")
        wait_for(lambda:motion_is("RUST_MOTION 0 0"),timeout=12)
        assert "RUST_STYLE_ERROR" not in log.read_text()
        print("PASS Rust motion policy, GTK animation setting, and CSS acceptance",flush=True)
    finally:
        stop(proc)
    wait_for(lambda:not surfaces("ghost-rust-native"))
    restored=launch("rust-test-restored",[shell,"start"])
    wait_for(lambda:surfaces("waybar"))
    print("PASS Waybar restored after Rust trial",flush=True)
