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

def ip(payload,proto,src=None,dst=None,frag=0x4000,dest=GUEST):
    src=PIP if src is None else src
    dst=GIP if dst is None else dst
    hdr=struct.pack("!BBHHHBBH4s4s",0x45,0,20+len(payload),42,frag,64,proto,0,src,dst)
    hdr=hdr[:10]+struct.pack("!H",check(hdr))+hdr[12:]
    return ether(dest,PEER,0x800,hdr+payload)

def icmp(typ,ident,seq,payload):
    p=struct.pack("!BBHHH",typ,0,0,ident,seq)+payload
    return p[:2]+struct.pack("!H",check(p))+p[4:]

def udp(src,dst,payload,source=None,target=None):
    source=PIP if source is None else source
    target=GIP if target is None else target
    p=struct.pack("!HHHH",src,dst,8+len(payload),0)+payload
    c=check(source+target+struct.pack("!BBH",0,17,len(p))+p) or 65535
    return p[:6]+struct.pack("!H",c)+p[8:]

def test(mode):
    global GIP
    GIP=bytes([10,0,2,15])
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
            assert b"GHOST_NATIVE_NET_OK" in boot and b"version=0.0.33 arch=x86_64" in boot,boot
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
            # Default deny: unsolicited echo, closed ports, and unsupported
            # protocols must not cause a transmitted frame.
            command(b"firewall",b"firewall: default deny; lab echo disabled")
            send(ip(icmp(8,123,456,b"blocked"),1))
            send(ip(udp(32123,9001,b"blocked"),17))
            send(ip(udp(32123,9999,b"blocked"),17))
            send(ip(b"unsupported",99))
            time.sleep(.15)
            status=command(b"firewall",b"lab echo disabled")
            assert int(re.search(rb"Filtered inbound: (\d+)",status)[1])>=4,status
            assert not select.select([sock],[],[],.2)[0]
            command(b"firewall echo-on",b"lab echo enabled")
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
            # DHCP DORA, with a changed lease and wrong transaction rejected.
            p.stdin.write(b"dhcp\r")
            f=get(0x800,17)
            assert f[:6]==BROADCAST and f[26:30]==b"\0"*4 and f[30:34]==b"\xff"*4
            assert struct.unpack("!HH",f[34:38])==(68,67)
            discover=f[42:14+struct.unpack("!H",f[16:18])[0]]
            assert discover[240:243]==b"\x35\x01\x01"
            xid=discover[4:8];lease=bytes([10,0,2,16])
            def dhcp_reply(kind,transaction):
                b=bytearray(240);b[0:3]=b"\x02\x01\x06";b[4:8]=transaction
                b[16:20]=lease;b[28:34]=GUEST;b[236:240]=bytes.fromhex("63825363")
                b+=bytes([53,1,kind,54,4])+PIP+bytes([1,4,255,255,255,0,255])
                return ip(udp(67,68,b,target=BROADCAST[:4]),17,dst=BROADCAST[:4],dest=BROADCAST)
            send(dhcp_reply(2,bytes(4)));send(dhcp_reply(2,xid))
            f=get(0x800,17)
            request=f[42:14+struct.unpack("!H",f[16:18])[0]]
            assert request[4:8]==xid and request[240:243]==bytes([53,1,3])
            assert bytes([50,4])+lease in request and bytes([54,4])+PIP in request
            send(dhcp_reply(5,xid))
            assert b"DHCP ACK: 10.0.2.16/24\r\n" in receive(PROMPT)
            GIP=lease
            command(b"net",b"IPv4: 10.0.2.16/24 peer 10.0.2.2\r\n")
            # DNS query/response, exact name and transaction ID.
            p.stdin.write(b"dns\r")
            f=get(0x806);assert f[28:32]==GIP
            send(arp(2,GUEST,PEER,PIP,GUEST,GIP))
            l=ipv(get(0x800,17),17)
            assert struct.unpack("!HH",l[:4])==(40001,53)
            query=l[8:];assert query[12:]==b"\x05ghost\x04test\0\0\x01\0\x01"
            answer=query[:2]+struct.pack("!HHHHH",0x8180,1,1,0,0)+query[12:]+struct.pack("!HHHIH",0xc00c,1,1,60,4)+PIP
            send(ip(udp(53,40001,bytes(2)+answer[2:]),17))
            send(ip(udp(53,40001,answer),17))
            assert b"DNS ghost.test = 10.0.2.2\r\n" in receive(PROMPT)
            # A normal process cannot open a network socket.
            command(b"run /bin/hello 4",b"exit 0\r\n")
            for i in range(5):
                p.stdin.write(b"socket\r")
                l=ipv(get(0x800,17),17)
                sport,dport=struct.unpack("!HH",l[:4])
                assert sport==41000+2*i and dport==9000 and l[8:]==b"ring3-socket"
                send(ip(udp(9000,sport,l[8:]),17))
                result=receive(PROMPT)
                assert b"Ring 3 UDP socket PASS\r\nexit 0\r\n" in result,result
            # Bounded TCP connection, checksum, retransmitted SYN, HTTP and FIN.
            def tcp(segport,seq,ack,flags,data=b"",remote=80):
                h=struct.pack("!HHIIBBHHH",remote,segport,seq,ack,0x50,flags,512,0,0)+data
                c=check(PIP+GIP+struct.pack("!BBH",0,6,len(h))+h)
                return ip(h[:16]+struct.pack("!H",c)+h[18:],6)
            def get_tcp():
                l=ipv(get(0x800,6),6)
                assert check(GIP+PIP+struct.pack("!BBH",0,6,len(l))+l)==0
                sp,dp,seq,ack,off,flags,window,_,_=struct.unpack("!HHIIBBHHH",l[:20])
                assert dp in (80,8080) and off==0x50
                return sp,seq,ack,flags,l[20:]
            p.stdin.write(b"http\r")
            sp,seq,ack,flags,data=get_tcp()
            assert flags==2 and not data
            assert get_tcp()==(sp,seq,ack,flags,data)  # bounded SYN retry
            peer_seq=1000
            send(tcp(sp,peer_seq,seq+2,0x12))  # wrong ACK
            send(tcp(sp,peer_seq,seq+1,0x12))
            assert get_tcp()==(sp,seq+1,peer_seq+1,0x10,b"")
            sp,seq,ack,flags,req=get_tcp()
            assert flags==0x18 and req.startswith(b"GET / HTTP/1.0\r\n") and b"Host: ghost.test\r\n" in req
            client_next=seq+len(req);peer_next=peer_seq+1
            part1=b"HTTP/1.0 200 OK\r\nContent-Length: 14\r\n\r\n"
            part2=b"ghost-http-ok!"
            # Reject a valid-checksum out-of-order response, then receive in sequence.
            send(tcp(sp,peer_next+len(part1),client_next,0x18,part2))
            assert get_tcp()==(sp,client_next,peer_next,0x10,b"")
            send(tcp(sp,peer_next,client_next,0x18,part1))
            peer_next+=len(part1)
            assert get_tcp()==(sp,client_next,peer_next,0x10,b"")
            send(tcp(sp,peer_next,client_next,0x19,part2))
            peer_next+=len(part2)+1
            assert get_tcp()==(sp,client_next,peer_next,0x10,b"")
            assert get_tcp()==(sp,client_next,peer_next,0x11,b"")
            send(tcp(sp,peer_next,client_next+1,0x10))
            result=receive(PROMPT)
            assert b"HTTP response:" in result and b"ghost-http-ok!" in result,result
            p.stdin.write(b"http\r")
            sp2,seq,ack,flags,data=get_tcp()
            assert sp2!=sp and flags==2
            send(tcp(sp2,0,seq+1,0x14))
            assert b"HTTP connection failed or timed out\r\n" in receive(PROMPT)
            p.stdin.write(b"dhcp\r")
            get(0x800,17)
            assert b"DHCP timeout or unsupported lease\r\n" in receive(PROMPT)
            command(b"net",b"IPv4: 10.0.2.16/24 peer 10.0.2.2\r\n")
            command(b"firewall echo-off",b"lab echo disabled")
            # Unsolicited or wrong-L2 TCP, stale UDP, and malformed TCP.
            stale=ip(udp(9000,41000,b"stale"),17)
            send(stale)
            send(tcp(43000,1,1,2,remote=8080))
            send(ip(b"short",6))
            forged=bytearray(ip(icmp(8,1,1,b"spoof"),1));forged[6:12]=bytes.fromhex("025047484f54")
            send(bytes(forged))
            time.sleep(.15)
            assert not select.select([sock],[],[],.2)[0]
            # Fault and deadline cancellation must release every socket slot.
            mem=command(b"mem",b"free pages: ")
            pages=re.search(rb"free pages: (\d+)",mem)[1]
            command(b"tcp fault",b"process fault vector 13\r\n")
            command(b"tcp timeout",b"process timeout\r\n")
            command(b"mem",b"free pages: "+pages+b"\r\n")
            # Native TCP application on a different permitted destination port.
            # Verify retransmission of unacknowledged data, segmented receive,
            # EOF, graceful close and re-use with fresh source ports.
            for _ in range(5):
                p.stdin.write(b"tcp\r")
                sport,seq,ack,flags,data=get_tcp()
                assert sport>=43000 and flags==2 and not data
                peer_seq=3000
                send(tcp(sport,peer_seq,seq+1,0x12,remote=8080))
                assert get_tcp()==(sport,seq+1,peer_seq+1,0x10,b"")
                sport,seq,ack,flags,data=get_tcp()
                assert flags==0x18 and data==b"ring3-tcp"
                # Ignore first segment, exercise retransmission.
                assert get_tcp()==(sport,seq,ack,flags,data)
                client_next=seq+len(data);peer_next=peer_seq+1
                send(tcp(sport,peer_next,client_next,0x18,data[:4],remote=8080))
                peer_next+=4
                send(tcp(sport,peer_next,client_next,0x19,data[4:],remote=8080))
                peer_next+=len(data)-4+1
                # Reading may send extra window-update ACKs.
                for i in range(20):
                    sp,ss,aa,fl,dd=get_tcp()
                    assert sp==sport and ss==client_next and not dd
                    if fl==0x11:
                        assert aa==peer_next
                        break
                    assert fl==0x10 and aa<=peer_next
                else:raise AssertionError("missing FIN")
                send(tcp(sport,peer_next,client_next+1,0x10,remote=8080))
                r=receive(PROMPT)
                assert b"Ring 3 TCP socket PASS\r\nexit 0\r\n" in r,r
            command(b"mem",b"free pages: "+pages+b"\r\n")
            status=command(b"firewall",b"lab echo disabled")
            assert int(re.search(rb"Filtered outbound: (\d+)",status)[1])>=5,status
            p.stdin.write(b"halt\r");receive(b"GhostOS halted\r\n")
            assert b"GHOST_NATIVE_PANIC" not in transcript and b"GHOST_NATIVE_USER_INVALID" not in transcript
            print(f"{mode}: PCI/VirtIO RX/TX, ARP timeout/reply, ICMP/UDP bidirectional, 270 ring-reuse exchanges, checksums, DHCP, DNS, Ring 3 sockets, TCP/HTTP, firewall, Ring 3 TCP PASS",flush=True)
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
