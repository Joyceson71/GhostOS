"""Idle process benchmark for a disposable nested GhostShell session."""
import json,os,statistics,time
from pathlib import Path

def sample(pid):
    proc=Path("/proc")/str(pid)
    fields=(proc/"stat").read_text().rsplit(")",1)[1].split()
    # utime, stime, cutime, cstime (reaped children included).
    cpu=sum(int(fields[i]) for i in (11,12,13,14))
    memory={}
    for line in (proc/"smaps_rollup").read_text().splitlines():
        if line.startswith(("Rss:","Pss:")):
            key,value,_=line.split();memory[key[:-1]]=int(value)/1024
    return fields[19],cpu,memory

def benchmark(shell,run,panel_pid,wait_for,out):
    rows=[];hz=os.sysconf("SC_CLK_TCK")
    for mode in ("classic","native","native","classic"):
        run(shell,mode)
        name="waybar" if mode=="classic" else "ghost-native"
        pid=wait_for(lambda:panel_pid(name))
        time.sleep(8)
        pid=wait_for(lambda:panel_pid(name))
        start,first,mem=sample(pid);t0=time.monotonic()
        rss=[];pss=[]
        for _ in range(20):
            time.sleep(1)
            stamp,last,mem=sample(pid)
            assert stamp==start and panel_pid(name)==pid,"Panel restarted during measurement"
            rss.append(mem["Rss"]);pss.append(mem["Pss"])
        elapsed=time.monotonic()-t0
        row={"mode":mode,"seconds":round(elapsed,2),"cpu_one_core_pct":round(100*(last-first)/hz/elapsed,3),
             "rss_mib_median":round(statistics.median(rss),2),"pss_mib_median":round(statistics.median(pss),2),
             "rss_mib_peak":round(max(rss),2)}
        rows.append(row);print("BENCH "+json.dumps(row),flush=True)
    result={"conditions":"Same isolated single-output nested Hyprland, Haunt theme, idle, private D-Bus, 8s warmup, 20s per trial. CPU includes reaped children, excludes compositor and persistent external services; memory panel process only.","trials":rows}
    (out/"benchmark.json").write_text(json.dumps(result,indent=2)+"\n")
    print("PASS four alternating idle benchmark trials",flush=True)
