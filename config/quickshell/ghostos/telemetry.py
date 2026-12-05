"""Read-only local telemetry; invoked only while the control island is open."""
import json
import pathlib
import shutil

def read(path, default=""):
    try:
        return pathlib.Path(path).read_text().strip()
    except (OSError, ValueError):
        return default

def snapshot():
    fields = read("/proc/stat").splitlines()
    cpu = [int(n) for n in fields[0].split()[1:9]] if fields else [0]*8
    mem = {}
    for line in read("/proc/meminfo").splitlines():
        key, _, value = line.partition(":")
        if key in ("MemTotal", "MemAvailable"):
            mem[key] = int(value.split()[0])
    total = mem.get("MemTotal", 0)
    disk = shutil.disk_usage("/")
    backlight = sorted(pathlib.Path("/sys/class/backlight").glob("*"))
    brightness = -1
    for device in backlight:
        try:
            maximum = int(read(device/"max_brightness"))
            if maximum > 0:
                brightness = round(100*int(read(device/"brightness"))/maximum)
                break
        except ValueError:
            continue
    return {"cpuTotal": sum(cpu), "cpuIdle": cpu[3]+cpu[4],
            "ram": round(100*(1-mem.get("MemAvailable", total)/total)) if total else -1,
            "disk": round(100*disk.used/disk.total), "brightness": brightness}

if __name__ == "__main__":
    print(json.dumps(snapshot(), separators=(",", ":")))
