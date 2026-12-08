"""Evidence-based, read-only diagnostic rules. No inference or repairs."""
from pathlib import Path
import time
from . import system_info

def cpu_samples(proc=Path("/proc"),pause=time.sleep):
    """Three consecutive half-second intervals; not a long-term load test."""
    values=[]
    first=system_info.cpu(system_info.read(proc/"stat"))
    for _ in range(3):
        pause(.5)
        last=system_info.cpu(system_info.read(proc/"stat"))
        values.append(system_info.busy(first,last))
        first=last
    return values

def percent(used,total):
    if used is None or total is None or total<=0 or not 0<=used<=total:return None
    return round(100*used/total,2)

def analyze(data,samples):
    alerts=[];missing=[]
    def add(code,level,evidence,meaning,next_check):
        alerts.append({"code":code,"severity":level,"evidence":evidence,
                       "interpretation":meaning,"next_check":next_check})
    mem=data["memory"];available=mem["available_mib"]
    if available is None:missing.append("available_memory")
    elif available<512:
        add("low_memory","warning",{"available_mib":available},
            "Low available memory; this may limit new applications or local model loading.",
            "Inspect memory usage in btop. Save work before closing unused applications.")
    memory_pressure=data["pressure_avg10"].get("memory",{}).get("full")
    if memory_pressure is None:missing.append("memory_full_pressure")
    elif memory_pressure>=1:
        add("memory_stall","warning",{"memory_full_avg10_percent":memory_pressure},
            "All non-idle tasks were stalled on memory for part of the recent 10-second average.",
            "Check btop and repeat the report during the slowdown. Avoid starting another model.")
    swap=percent(mem["swap_used_mib"],mem["swap_total_mib"])
    # Allocated swap is not the same as active swapping.
    if swap is not None and swap>=90:
        add("swap_capacity","warning",{"swap_used_percent":swap},
            "Most configured swap is allocated; this alone does not prove active swapping.",
            "Check memory pressure and available RAM before changing swap settings.")
    if len(samples)!=3 or any(x is None for x in samples):missing.append("cpu_samples")
    elif all(x>=90 for x in samples):
        add("cpu_busy","warning",{"cpu_busy_percent":samples,"interval_seconds":.5},
            "CPU was busy across three short samples; this does not establish a persistent fault.",
            "Inspect CPU usage in btop and repeat while the problem is occurring.")
    pressure=data["pressure_avg10"].get("io",{}).get("full")
    if pressure is None:missing.append("io_full_pressure")
    elif pressure>=5:
        add("io_stall","warning",{"io_full_avg10_percent":pressure},
            "All non-idle tasks were stalled on I/O for part of the recent 10-second average.",
            "Inspect disk activity in btop and check free space. Do not change storage settings based on one sample.")
    disk=data["root_storage"]
    if not disk or disk["free_mib"] is None or disk["used_percent"] is None:missing.append("root_storage")
    else:
        if disk["free_mib"]<1024 or disk["used_percent"]>=90:
            add("disk_space","warning",{"free_mib":disk["free_mib"],"used_percent":disk["used_percent"]},
                "Root filesystem space is low by the configured threshold.",
                "Review large files with the file manager. Back up important files before deleting anything.")
    for scope,count in data["failed_units"].items():
        if count is None:missing.append(scope+"_failed_units")
        elif count>0:
            add(scope+"_failed_units","warning",{"failed_units":count},
                "One or more units are currently failed; the count does not establish their cause.",
                "Inspect using systemctl --failed --no-pager" if scope=="system" else "Inspect using systemctl --user --failed --no-pager")
    net=data["network"]
    if net["up"]==0:
        add("network_link","info",{"non_loopback_interfaces":net["non_loopback_interfaces"],"up":0,"unknown":net["unknown"]},
            "No non-loopback interface reported an up link. Internet connectivity was not tested.",
            "Check Wi-Fi or Ethernet in GhostCenter; an unknown link state is not proof of disconnection.")
    for index,battery in enumerate(data["batteries"],1):
        if battery["percent"] is None or battery["status"] is None:missing.append("battery_"+str(index))
        elif battery["percent"]<=15 and battery["status"]=="Discharging":
            add("low_battery","warning",{"battery":index,"percent":battery["percent"],"status":battery["status"]},
                "Battery is low and discharging.","Connect a charger and save open work.")
    # Optional hardware data may be absent on desktops or unsupported drivers.
    if data["gpu_busy_percent"] is None:missing.append("gpu_usage_optional")
    if not data["boot_seconds"]:missing.append("boot_timing_optional")
    status="attention" if any(a["severity"]=="warning" for a in alerts) else "observations" if alerts else "no_threshold_warning"
    return {"status":status,"findings":alerts,"unavailable":missing,
            "derived":{"ram_used_percent":percent(mem["used_mib"],mem["total_mib"]),"swap_used_percent":swap,
                       "cpu_samples_percent":samples,"cpu_sample_interval_seconds":.5},
            "note":"Heuristic thresholds only, not root-cause proof or hardware certification. No repairs or model inference. Repeat during the symptom."}

def collect(snapshot=system_info.collect,sample=cpu_samples):
    data=snapshot()
    samples=sample()
    return {"observations":data,"assessment":analyze(data,samples)}
