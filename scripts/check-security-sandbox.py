#!/usr/bin/env python3
"""Real, disposable sandbox probe using Luna's production command builder."""
import argparse
import os
from pathlib import Path
import sys
import tempfile
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"lib/ghostos"))
from luna_core import actions

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require",action="store_true")
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="ghostos-sandbox-") as tmp:
        base=Path(tmp);repo=base/"repo";repo.mkdir()
        private=base/"outside.txt";private.write_text("disposable fixture")
        original=repo/"original.txt";original.write_text("unchanged")
        probe=repo/"probe.py";probe.write_text("print('SANDBOX_READY')\n")
        try:
            first=actions.capture(actions.sandbox_argv(repo,"probe.py"),10)
        except (ValueError,OSError):
            first={}
        if first.get("state")!="completed" or first.get("stdout","").strip()!="SANDBOX_READY":
            print("Sandbox runtime unavailable; no unsandboxed fallback.")
            return 1 if args.require else 77
        host_net=os.readlink("/proc/self/ns/net")
        host_pid=os.readlink("/proc/self/ns/pid")
        probe.write_text(
            "import os,pathlib\n"
            "assert os.readlink('/proc/self/ns/net') != "+repr(host_net)+"\n"
            "assert os.readlink('/proc/self/ns/pid') != "+repr(host_pid)+"\n"
            "assert not pathlib.Path("+repr(str(private))+").exists()\n"
            "assert os.environ.get('HOME') == '/tmp'\n"
            "assert 'GHOSTOS_TEST_SECRET' not in os.environ\n"
            "assert pathlib.Path('/workspace/original.txt').read_text() == 'unchanged'\n"
            "try:\n"
            "    pathlib.Path('/workspace/original.txt').write_text('changed')\n"
            "except OSError:\n"
            "    pass\n"
            "else:\n"
            "    raise AssertionError('Workspace write was allowed')\n"
            "pathlib.Path('/tmp/fixture.txt').write_text('temporary')\n"
            "assert int(next(line.split()[1] for line in pathlib.Path('/proc/self/status').read_text().splitlines() if line.startswith('CapEff:')),16)==0\n"
            "print('ISOLATION_VERIFIED')\n")
        os.environ["GHOSTOS_TEST_SECRET"]="disposable fixture"
        result=actions.capture(actions.sandbox_argv(repo,"probe.py"),10)
        if result["state"]!="completed" or result["stdout"].strip()!="ISOLATION_VERIFIED" or original.read_text()!="unchanged":
            print("Sandbox isolation regression.")
            return 1
    print("Real sandbox probe passed: network/PID namespaces, read-only workspace, private path, clean environment, temporary writes, zero capabilities.")
    return 0
if __name__=="__main__":raise SystemExit(main())
