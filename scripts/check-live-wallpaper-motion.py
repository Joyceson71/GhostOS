#!/usr/bin/env python3
"""Physical desktop smoke test for one live wallpaper region (empty workspace only)."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import time
from PIL import Image, ImageChops, ImageStat

def result(*args):
    return subprocess.check_output(args, text=True).strip()

def workspace():
    return json.loads(result("hyprctl", "activeworkspace", "-j"))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(Path.home()/".config/quickshell/luna-wallpaper"))
    parser.add_argument("--region", required=True, help="grim region, e.g. '810,140 530x590'")
    parser.add_argument("--seconds", type=float, default=.9)
    args = parser.parse_args()
    def ipc(name):
        return result("qs", "ipc", "-p", args.config, "call", "wallpaper", name)
    start = workspace()
    if start["windows"]:
        raise SystemExit("Expose an empty workspace first; app contents are not sampled.")
    path = ipc("status")
    clock = ipc("motion")
    if not path or ":" not in clock or ipc("error"):
        raise SystemExit("Renderer not ready.")
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp)
        subprocess.run(["grim", "-g", args.region, "-t", "png", str(p/"a.png")], check=True)
        time.sleep(args.seconds)
        later = workspace()
        if later["id"] != start["id"] or later["windows"] or ipc("status") != path:
            raise SystemExit("Workspace or theme changed; not capturing another frame.")
        subprocess.run(["grim", "-g", args.region, "-t", "png", str(p/"b.png")], check=True)
        with Image.open(p/"a.png") as a, Image.open(p/"b.png") as b:
            difference = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
        hist = difference.convert("L").histogram()
        fraction = sum(hist[8:])/sum(hist)
        means = [round(v,2) for v in ImageStat.Stat(difference).mean]
        print(f"{Path(path).stem}: mean RGB {means}, {fraction:.1%} of pixels changed >=8/255")
        assert ipc("motion") != clock, "Animation clock stalled"
        assert fraction >= .02, "Fewer than 2% of the selected scene pixels visibly changed"

if __name__ == "__main__":
    main()
