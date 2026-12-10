#!/usr/bin/env python3
"""Profile fixed Luna workloads without treating build-contended timings as benchmarks."""
import argparse
import json
from pathlib import Path
import runpy
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
profile=runpy.run_path(str(ROOT/"scripts/luna-service-profile.py"))
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT/"lib/ghostos"))
from luna_core import service

def build_idle():
    p=subprocess.run(["/usr/bin/pgrep","-x","makepkg"],capture_output=True,timeout=5)
    if p.returncode==0:return False
    if p.returncode==1:return True
    raise ValueError("Cannot establish kernel build state")

def status_workload(request=service.request,sample=profile["sample"]):
    snapshots=[sample()]
    timings=[]
    for _ in range(5):
        start=time.monotonic_ns()
        reply=request("status")
        elapsed=time.monotonic_ns()-start
        if reply.get("service")!="ready" or reply.get("memory")!="ready":
            raise ValueError("Luna status protocol did not confirm readiness")
        timings.append(round(elapsed/1e6,3))
        snapshots.append(sample())
    return {"mode":"status_smoke","request_count":len(timings),"request_ms":timings,
            "services":profile["summarize"](snapshots),"performance_qualified":False,
            "scope":"Fixed status-only requests; no inference, microphone or chat. Timings are exploratory."}

def inference_workload():
    if not build_idle():raise ValueError("Active kernel build; inference benchmark blocked")
    snapshots=[profile["sample"]()]
    # The existing explicit audit may start Ollama and change temporary model residency.
    # Capture to a private temporary file rather than potentially blocking on pipe output.
    import tempfile
    with tempfile.TemporaryFile() as log, tempfile.TemporaryFile() as err:
        with subprocess.Popen([sys.executable,"-B",str(ROOT/"scripts/check-luna-performance.py")],
                              cwd=ROOT,stdout=log,stderr=err) as proc:
            deadline=time.monotonic()+300
            try:
                while proc.poll() is None:
                    if time.monotonic()>=deadline:raise ValueError("Workload deadline exceeded")
                    if not build_idle():raise ValueError("Kernel build started during benchmark")
                    time.sleep(0.5)
                    snapshots.append(profile["sample"]())
                if proc.returncode:raise ValueError("Existing Luna performance audit failed")
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:proc.kill();proc.wait()
        log.seek(0)
        raw=log.read(262145)
        if len(raw)>262144:raise ValueError("Oversized benchmark output")
        audit=json.loads(raw)
    if not build_idle():raise ValueError("Kernel build detected after benchmark")
    return {"mode":"synthetic_inference_voice","audit":audit,
            "services":profile["summarize"](snapshots),"performance_qualified":False,
            "scope":"Exploratory fixed prompts and synthetic audio; not a real workload qualification. External backend resource use may not be in Luna's unit."}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inference",action="store_true",help="Explicitly run the local model and synthetic audio audit, only with no active makepkg")
    a=parser.parse_args()
    try:
        print(json.dumps(inference_workload() if a.inference else status_workload(),indent=2))
    except (ValueError,OSError,subprocess.SubprocessError) as exc:parser.exit(1,"BLOCKED: "+str(exc)+"\n")
if __name__=="__main__":main()
