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

def tree_sample(pid):
    root_stamp,cpu,mem=sample(pid)
    total=dict(mem);seen={pid};queue=[pid]
    while queue:
        parent=queue.pop()
        children=set()
        for task in (Path("/proc")/str(parent)/"task").glob("*"):
            try:children.update((task/"children").read_text().split())
            except OSError:continue
        for child in map(int,children):
            if child in seen:continue
            seen.add(child);queue.append(child)
            try:_,ticks,metrics=sample(child)
            except (OSError,ValueError,IndexError):continue
            cpu+=ticks
            for key in total:total[key]+=metrics.get(key,0)
    return root_stamp,cpu,total

def benchmark(shell,run,panel_pid,wait_for,out,surfaces):
    rows=[];hz=os.sysconf("SC_CLK_TCK")
    duration=int(os.environ.get("GHOST_BENCHMARK_SECONDS","0"))
    if duration and not 15<=duration<=300:raise ValueError("Benchmark duration must be 15–300 seconds")
    native_only=os.environ.get("GHOST_BENCHMARK_NATIVE_ONLY")=="1"
    def memory_breakdown(pid):
        # Aggregate only memory categories, no host paths or application data.
        buckets={}
        category="other"
        for line in (Path("/proc")/str(pid)/"smaps").read_text().splitlines():
            fields=line.split(None,5)
            if fields and "-" in fields[0] and len(fields)>=5 and len(fields[1])==4:
                path=fields[5] if len(fields)==6 else ""
                if path=="[heap]" or not path or path.startswith("[anon"):category="heap_and_anonymous"
                elif "libgtk" in path or "libgdk" in path or "libpango" in path or "libcairo" in path:category="gtk_rendering"
                elif "python" in path or "libgirepository" in path:category="python_and_bindings"
                elif path.startswith("/"):category="other_mapped_files"
                else:category="other"
            elif line.startswith("Pss:"):
                buckets[category]=buckets.get(category,0)+int(line.split()[1])/1024
        return {key:round(value,2) for key,value in sorted(buckets.items())}
    def trial(mode,count,seconds):
        seconds=duration or seconds
        name="waybar" if mode=="classic" else "ghost-native"
        old=panel_pid(name);tstart=time.monotonic()
        run(shell,"restart" if old else mode)
        pid=wait_for(lambda:(v:=panel_pid(name)) and v!=old and len(surfaces(name))>=count and v)
        startup=time.monotonic()-tstart
        time.sleep(8)
        stamp,first,mem=sample(pid);_,tree_first,_=tree_sample(pid);t0=time.monotonic()
        rss=[];pss=[];tree_pss=[]
        for _ in range(seconds):
            time.sleep(1)
            current,last,mem=sample(pid);_,tree_last,tree_mem=tree_sample(pid)
            assert stamp==current and panel_pid(name)==pid,"Panel restarted during measurement"
            rss.append(mem["Rss"]);pss.append(mem["Pss"]);tree_pss.append(tree_mem["Pss"])
        elapsed=time.monotonic()-t0
        row={"mode":mode,"outputs":count,"seconds":round(elapsed,2),"startup_seconds":round(startup,3),
             "cpu_one_core_pct":round(100*(last-first)/hz/elapsed,3),
             "tree_cpu_one_core_pct":round(100*(tree_last-tree_first)/hz/elapsed,3),
             "rss_mib_median":round(statistics.median(rss),2),"pss_mib_median":round(statistics.median(pss),2),
             "tree_pss_mib_median":round(statistics.median(tree_pss),2)}
        row["panel_pss_breakdown_mib"]=memory_breakdown(pid)
        rows.append(row);print("BENCH "+json.dumps(row),flush=True)
        (out/"benchmark.json").write_text(json.dumps({"conditions":"Haunt theme, isolated nested Hyprland, private D-Bus, 8s warmup. Startup is mode request to mapped surface, not boot time. CPU includes reaped children; tree includes live direct descendants; compositor and external services excluded.","trials":rows},indent=2)+"\n")
    for mode in (("native",) if native_only else ("classic","native")):trial(mode,1,20)
    original={m["name"] for m in json.loads(run("hyprctl","-j","monitors"))}
    run("hyprctl","output","create","headless")
    second=wait_for(lambda:[m["name"] for m in json.loads(run("hyprctl","-j","monitors")) if m["name"] not in original])
    try:
        for mode in (("native",) if native_only else ("native","classic")):trial(mode,2,15)
    finally:run("hyprctl","output","remove",second[0])
    print("PASS single and dual output benchmark trials",flush=True)
