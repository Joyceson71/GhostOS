"""Read-only host frequency and inference metrics; no power overrides."""
from pathlib import Path
import statistics
import time
from . import system_info

def clocks(root=Path("/sys/devices/system/cpu")):
    rows=[]
    for path in sorted(root.glob("cpu[0-9]*/cpufreq"))[:256]:
        def value(name):
            try:
                n=int((path/name).read_text().strip())
                return round(n/1000,1) if 0<n<=20000000 else None
            except (OSError,ValueError):return None
        rows.append({"cpu":path.parent.name,"current_mhz":value("scaling_cur_freq"),
                     "policy_min_mhz":value("scaling_min_freq"),"policy_max_mhz":value("scaling_max_freq")})
    return rows

def report():
    data=system_info.collect()
    rows=clocks()
    observed=[r for r in rows if r["current_mhz"] is not None and r["policy_min_mhz"] is not None]
    below=[r["cpu"] for r in observed if r["current_mhz"]<.8*r["policy_min_mhz"]]
    return {"cpu_busy_percent":data.get("cpu_busy_percent"),"memory":data.get("memory"),
            "frequencies":rows,"below_policy_min":below,
            "note":"Instantaneous driver-reported clocks, not proof of throttling or its cause. Compare under load; no power settings changed."}

def summarize(rows):
    def median(key):
        values=[r[key] for r in rows if type(r.get(key)) in (int,float) and r[key]>=0]
        return round(statistics.median(values),3) if values else None
    return {"runs":len(rows),"median_wall_seconds":median("wall_seconds"),
            "median_first_text_seconds":median("first_text_seconds"),
            "median_tokens_per_second":median("tokens_per_second"),
            "median_load_seconds":median("load_seconds"),
            "note":"Compare load, prompt evaluation and generation separately. Wall time also depends on generated token count."}

def benchmark(backend,settings,runs):
    if type(runs) is not int or not 1<=runs<=3:raise ValueError("Use one to three runs")
    from .provider import BackendError
    rows=[]
    for index in range(runs):
        metrics={};before=clocks()
        answer="".join(backend.stream(settings,"Reply with exactly: Luna is ready.",metrics=metrics))
        if not answer.strip():raise BackendError("Empty benchmark response")
        rows.append({"run":index+1,**metrics,"expected_reply":answer.strip()=="Luna is ready.",
                     "clocks_before":before,"clocks_after":clocks()})
    return {"runs":rows,"summary":summarize(rows),"note":"Fixed prompt; no chat contents saved. Backend startup excluded. First run may be warm."}
