#!/usr/bin/env python3
"""Exercise native Ethernet on a private loopback-only QEMU socket link."""
import hashlib
import os
from pathlib import Path
import re
import select
import shutil
import socket
import struct
import subprocess
import tempfile
import time

ROOT=Path(__file__).resolve().parent
IMAGE=ROOT/"build/ghost-native.iso"
FIRMWARE=Path("/usr/share/edk2/x64")
PROMPT=b"ghost> "
GUEST=bytes.fromhex("525400474815")
PEER=bytes.fromhex("025047484f53")
GIP=bytes([10,0,2,15])
PIP=bytes([10,0,2,2])
BROADCAST=b"\xff"*6

def check(data):
    if len(data)%2:data+=b"\0"
    s=sum(struct.unpack("!%dH"%(len(data)//2),data))
    while s>>16:s=(s&65535)+(s>>16)
    return (~s)&65535

def ether(dest,src,typ,payload):
    return (dest+src+struct.pack("!H",typ)+payload).ljust(60,b"\0")

def arp(op,dest,sha,spa,tha,tpa):
    return ether(dest,sha,0x806,struct.pack("!HHBBH",1,0x800,6,4,op)+sha+spa+tha+tpa)

def ip(payload,proto,src=PIP,dst=GIP,frag=0x4000):
    hdr=struct.pack("!BBHHHBBH4s4s",0x45,0,20+len(payload),42,frag,64,proto,0,src,dst)
    hdr=hdr[:10]+struct.pack("!H",check(hdr))+hdr[12:]
    return ether(GUEST,PEER,0x800,hdr+payload)

def icmp(typ,ident,seq,payload):
    p=struct.pack("!BBHHH",typ,0,0,ident,seq)+payload
    return p[:2]+struct.pack("!H",check(p))+p[4:]

def udp(src,dst,payload,source=PIP,target=GIP):
    p=struct.pack("!HHHH",src,dst,8+len(payload),0)+payload
    c=check(source+target+struct.pack("!BBH",0,17,len(p))+p) or 65535
    return p[:6]+struct.pack("!H",c)+p[8:]

def test(mode):
    with tempfile.TemporaryDirectory(prefix="ghost-net-") as work, socket.socket() as server:
        server.bind(("127.0.0.1",0));server.listen(1);server.settimeout(10)
        port=server.getsockname()[1]
        cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp","1","-m","128",
             "-nodefaults","-display","none","-serial","stdio","-monitor","none","-no-reboot",
             "-cdrom",str(IMAGE),"-boot","d",
             "-netdev",f"socket,id=lab,connect=127.0.0.1:{port}",
             "-device","virtio-net-pci,netdev=lab,disable-modern=on,mac=52:54:00:47:48:15"]
        if mode=="UEFI":
            vars_path=Path(work)/"vars.fd"
            shutil.copyfile(FIRMWARE/"OVMF_VARS.4m.fd",vars_path)
            cmd+=["-drive",f"if=pflash,format=raw,readonly=on,file={FIRMWARE/'OVMF_CODE.4m.fd'}",
                  "-drive",f"if=pflash,format=raw,file={vars_path}"]
        p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=0)
        pending=bytearray();transcript=bytearray();sock=None
        def receive(marker,timeout=15):
            deadline=time.monotonic()+timeout
            while marker not in pending:
                left=deadline-time.monotonic()
                if left<=0 or not select.select([p.stdout],[],[],left)[0]:
                    raise AssertionError(f"{mode}: timeout {marker!r}: {bytes(transcript[-1800:])!r}")
                data=os.read(p.stdout.fileno(),4096)
                if not data:raise AssertionError("guest exited")
                pending.extend(data);transcript.extend(data)
                if len(transcript)>1024*1024:raise AssertionError("oversized log")
            end=pending.index(marker)+len(marker);r=bytes(pending[:end]);del pending[:end];return r
        def command(line,expected):
            p.stdin.write(line+b"\r");r=receive(PROMPT)
            assert expected in r,(line,r);return r
        try:
            sock,_=server.accept();sock.settimeout(5)
            def exact(n):
                out=bytearray()
                while len(out)<n:
                    part=sock.recv(n-len(out))
                    if not part:raise AssertionError("link closed")
                    out.extend(part)
                return bytes(out)
            def wire():
                n=struct.unpack("!I",exact(4))[0]
                assert 14<=n<=1514,n
                return exact(n)
            def send(f):sock.sendall(struct.pack("!I",len(f))+f)
            def get(typ,proto=None):
                # Firmware traffic can precede the kernel, ignore unrelated frames.
                deadline=time.monotonic()+5
                while time.monotonic()<deadline:
                    f=wire()
                    if f[6:12]==GUEST and f[12:14]==struct.pack("!H",typ) and (proto is None or len(f)>=34 and f[23]==proto):return f
                raise AssertionError("missing packet")
            def ipv(f,proto):
                assert f[:6]==PEER and f[6:12]==GUEST
                h=f[14:34];assert h[0]==0x45 and h[9]==proto and check(h)==0
                assert h[12:16]==GIP and h[16:20]==PIP
                n=struct.unpack("!H",h[2:4])[0];assert 20<=n<=len(f)-14
                return f[34:14+n]
            boot=receive(PROMPT,45)
            assert b"GHOST_NATIVE_NET_OK" in boot and b"version=0.0.19 arch=x86_64" in boot,boot
            command(b"net",b"VirtIO network: active\r\n")
            command(b"devices",b"PCI drivers bound: 1\r\n")
            p.stdin.write(b"ping\r")
            f=get(0x806)
            assert f[:6]==BROADCAST and f[20:22]==b"\0\1" and f[28:32]==GIP and f[38:42]==PIP,f
            # No response: prove bounded timeout.
            assert b"ARP timeout\r\n" in receive(PROMPT)
            p.stdin.write(b"ping\r")
            get(0x806)
            # Wrong target IP is rejected, then answer the real request.
            send(arp(2,GUEST,PEER,PIP,GUEST,bytes([10,0,2,99])))
            send(arp(2,GUEST,PEER,PIP,GUEST,GIP))
            l=ipv(get(0x800,1),1)
            assert l[0]==8 and check(l)==0 and l[8:]==b"ghost",l
            ident,seq=struct.unpack("!HH",l[4:8])
            # Invalid ICMP checksum, then valid response.
            bad=bytearray(icmp(0,ident,seq,l[8:]));bad[-1]^=1
            send(ip(bytes(bad),1))
            send(ip(icmp(0,ident,seq,l[8:]),1))
            assert b"ICMP echo reply from 10.0.2.2\r\n" in receive(PROMPT)
            p.stdin.write(b"udp ghost-udp\r")
            l=ipv(get(0x800,17),17)
            assert struct.unpack("!HHH",l[:6])==(40000,9000,len(l)) and l[8:]==b"ghost-udp",l
            assert check(GIP+PIP+struct.pack("!BBH",0,17,len(l))+l)==0
            bad=bytearray(udp(9000,40000,l[8:]));bad[-1]^=1
            send(ip(bytes(bad),17))
            send(ip(udp(9000,40000,l[8:]),17))
            assert b"UDP echo reply: ghost-udp\r\n" in receive(PROMPT)
            # Verify receive-side ARP, ICMP and UDP services at idle prompt.
            send(arp(1,BROADCAST,PEER,PIP,b"\0"*6,GIP))
            f=get(0x806);assert f[20:22]==b"\0\2" and f[22:28]==GUEST and f[32:38]==PEER
            send(ip(icmp(8,123,456,b"peer-test"),1))
            l=ipv(get(0x800,1),1);assert l==icmp(0,123,456,b"peer-test")
            send(ip(udp(32123,9001,b"echo"),17))
            l=ipv(get(0x800,17),17);assert l==udp(9001,32123,b"echo",GIP,PIP)
            # Exercise reuse across the 256-entry virtqueue ring boundary.
            for i in range(270):
                payload=struct.pack("!H",i)
                send(ip(udp(32123,9001,payload),17))
                l=ipv(get(0x800,17),17)
                assert l==udp(9001,32123,payload,GIP,PIP)
            # Fragment and truncated payload must not elicit an echo.
            send(ip(icmp(8,1,1,b"fragment"),1,frag=0x2000))
            send(ip(udp(32123,9001,b"bad"),17)[:42])
            bad=bytearray(ip(icmp(8,1,1,b"bad-ip"),1));bad[24]^=1
            send(bytes(bad))
            time.sleep(.1)
            status=command(b"net",b"VirtIO network: active\r\n")
            assert int(re.search(rb"Rejected frames: (\d+)",status)[1])>=6,status
            assert not select.select([sock],[],[],.2)[0],"unexpected response to invalid frame"
            p.stdin.write(b"halt\r");receive(b"GhostOS halted\r\n")
            assert b"GHOST_NATIVE_PANIC" not in transcript and b"GHOST_NATIVE_USER_INVALID" not in transcript
            print(f"{mode}: PCI/VirtIO RX/TX, ARP timeout/reply, ICMP/UDP bidirectional, 270 ring-reuse exchanges, checksums, malformed frames PASS",flush=True)
        finally:
            if sock:sock.close()
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()

if __name__=="__main__":
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    subprocess.run(["make","iso"],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    before=hashlib.sha256(IMAGE.read_bytes()).digest()
    for mode in ("BIOS","UEFI"):test(mode)
    assert hashlib.sha256(IMAGE.read_bytes()).digest()==before
