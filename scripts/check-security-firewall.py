#!/usr/bin/env python3
"""Validate candidate nftables policy only in an isolated network namespace."""
import argparse
import json
import os
import socket
import time
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
POLICY=ROOT/"security/ghostos-firewall.nft"

def traffic():
    """Two private network namespaces connected by a disposable veth pair."""
    def run(args):
        return subprocess.check_output(args,text=True,timeout=5)
    child=subprocess.Popen(["unshare","-n","sleep","30"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            if child.poll() is not None:raise RuntimeError("Peer namespace exited")
            if os.readlink(f"/proc/{child.pid}/ns/net")!=os.readlink("/proc/self/ns/net"):break
            time.sleep(.02)
        else:raise RuntimeError("Peer namespace not ready")
        prefix=["nsenter","-t",str(child.pid),"-n","--"]
        run(["ip","link","set","lo","up"])
        run(["ip","link","add","ghs0","type","veth","peer","name","ghs1"])
        run(["ip","link","set","ghs1","netns",str(child.pid)])
        run(["ip","addr","add","192.0.2.1/24","dev","ghs0"])
        run(["ip","-6","addr","add","2001:db8::1/64","dev","ghs0","nodad"])
        run(["ip","link","set","ghs0","up"])
        for cmd in (["ip","link","set","lo","up"],["ip","addr","add","192.0.2.2/24","dev","ghs1"],
                    ["ip","-6","addr","add","2001:db8::2/64","dev","ghs1","nodad"],["ip","link","set","ghs1","up"]):
            run(prefix+cmd)
        for family,host,peer in ((socket.AF_INET,"192.0.2.1","192.0.2.2"),(socket.AF_INET6,"2001:db8::1","2001:db8::2")):
            # A TCP listener exists; peer connection must time out, not succeed.
            with socket.socket(family,socket.SOCK_STREAM) as listener:
                listener.bind((host,0));listener.listen()
                port=listener.getsockname()[1]
                code="import socket; s=socket.socket("+str(int(family))+",socket.SOCK_STREAM); s.settimeout(.7)\ntry:\n s.connect("+repr((host,port))+")\nexcept TimeoutError:\n print('BLOCKED')\nelse:\n raise SystemExit(1)"
                assert run(prefix+[sys.executable,"-c",code]).strip()=="BLOCKED"
            # UDP to an actual bound socket must likewise not arrive.
            with socket.socket(family,socket.SOCK_DGRAM) as listener:
                listener.bind((host,0));listener.settimeout(.4)
                code="import socket; s=socket.socket("+str(int(family))+",socket.SOCK_DGRAM); s.sendto(b'fixture',"+repr((host,listener.getsockname()[1]))+")"
                run(prefix+[sys.executable,"-c",code])
                try:listener.recvfrom(64)
                except TimeoutError:pass
                else:raise AssertionError("Unsolicited UDP reached listener")
            # An outbound TCP exchange and tracked reply must work.
            code="import socket; s=socket.socket("+str(int(family))+",socket.SOCK_STREAM); s.bind(("+repr(peer)+",0)); s.listen(); s.settimeout(3); print(s.getsockname()[1],flush=True); c,_=s.accept(); c.settimeout(2); c.sendall(c.recv(32)); c.close()"
            server=subprocess.Popen(prefix+[sys.executable,"-c",code],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
            try:
                import select
                if not select.select([server.stdout],[],[],3)[0]:raise RuntimeError("Peer server timeout")
                port=int(server.stdout.readline())
                with socket.socket(family,socket.SOCK_STREAM) as client:
                    client.settimeout(2);client.connect((peer,port));client.sendall(b"fixture")
                    assert client.recv(32)==b"fixture"
                assert server.wait(timeout=3)==0
            finally:
                if server.poll() is None:server.kill()
                server.wait()
                server.stdout.close()
    finally:
        child.terminate();child.wait(timeout=3)
    print("IPv4/IPv6 unsolicited TCP and UDP blocked; outbound TCP and tracked replies passed.")

def isolated(original_namespace):
    if os.readlink("/proc/self/ns/net")==original_namespace:
        raise RuntimeError("Refusing firewall changes outside isolated network namespace")

    def nft(*args):
        return subprocess.check_output(["nft",*args],text=True,timeout=5)
    nft("-c","-f",str(POLICY))
    nft("add","table","inet","unrelated_fixture")
    nft("-f",str(POLICY))
    nft("-f",str(POLICY))
    rules=json.loads(nft("-j","list","table","inet","ghostos_host"))["nftables"]
    chains={r["chain"]["name"]:r["chain"] for r in rules if "chain" in r}
    assert {name:chain["policy"] for name,chain in chains.items()}=={"input":"drop","forward":"drop","output":"accept"}
    assert all(name==chain["hook"] for name,chain in chains.items())
    assert "unrelated_fixture" in nft("list","tables")
    traffic()
    nft("destroy","table","inet","ghostos_host")
    tables=nft("list","tables")
    assert "unrelated_fixture" in tables and "ghostos_host" not in tables
    print("Isolated nftables syntax, reload, base policies and unrelated-table preservation passed.")
    return 0

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require",action="store_true")
    args=parser.parse_args()
    text=POLICY.read_text()
    assert "flush ruleset" not in text and "destroy table inet ghostos_host" in text
    assert text.count("policy drop;")==2 and text.count("policy accept;")==1
    assert "tcp dport" not in text
    for rule in ("iifname \"lo\" accept","ct state established,related accept",
                 "udp sport 67 udp dport 68 accept","udp sport 547 udp dport 546 accept",
                 "meta l4proto { icmp, ipv6-icmp } accept",
                 "ip ttl 255 udp dport 5353 accept","ip6 hoplimit 255 udp dport 5353 accept"):
        assert rule in text,rule
    if any(not shutil.which(tool) for tool in ("nft","unshare","ip","nsenter")):
        print("Runtime tools unavailable; static policy verified.")
        return 1 if args.require else 77
    # Probe permission in a separate namespace, never against the host ruleset.
    probe=subprocess.run(["unshare","-Urn","nft","list","tables"],capture_output=True,timeout=5)
    if probe.returncode:
        print("Isolated nftables execution unavailable; static policy verified.")
        return 1 if args.require else 77
    # Invoke an internal function directly only via the isolated child.
    return subprocess.run(["unshare","-Urn",sys.executable,"-B","-c",
        "import runpy,sys; sys.exit(runpy.run_path(sys.argv[1])['isolated'](sys.argv[2]))",
        str(Path(__file__).resolve()),os.readlink("/proc/self/ns/net")],timeout=45).returncode

if __name__=="__main__":raise SystemExit(main())
