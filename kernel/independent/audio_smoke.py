#!/usr/bin/env python3
"""Verify HDA DMA playback using a private QEMU WAV capture, never host speakers."""
import hashlib
import math
import os
from pathlib import Path
import select
import shutil
import struct
import subprocess
import tempfile
import time
from removable_smoke import make_disk, DATA

ROOT=Path(__file__).resolve().parent
IMAGE=ROOT/"build/ghost-native.iso"
FIRMWARE=Path("/usr/share/edk2/x64")
PROMPT=b"ghost> "

def wav_bytes(rate,channels,frames,freq):
    data=b"".join(struct.pack("<h",round(10000*math.sin(2*math.pi*hz*i/rate)))
                  for i in range(frames) for hz in ([freq] if channels==1 else [freq,990]))
    return b"RIFF"+struct.pack("<I",36+len(data))+b"WAVEfmt "+struct.pack("<IHHIIHH",16,1,channels,rate,rate*channels*2,channels*2,16)+b"data"+struct.pack("<I",len(data))+data

def fixture(path):
    make_disk(path)
    files=[(b"MONO    WAV",wav_bytes(48000,1,6000,660)),(b"STEREO  WAV",wav_bytes(44100,2,3000,880)),
           (b"BAD     WAV",b"RIFF\0\0\0\0WAVE")]
    with path.open("r+b") as f:
        root=bytearray(512);fat=bytearray(512)
        struct.pack_into("<III",fat,0,0xffffff8,0xfffffff,0xfffffff)
        c=3
        for i,(name,b) in enumerate(files):
            start=c;n=(len(b)+511)//512
            e=bytearray(32);e[:11]=name;e[11]=32
            struct.pack_into("<HI",e,26,start,len(b));root[i*32:(i+1)*32]=e
            for j in range(n):
                struct.pack_into("<I",fat,c*4,c+1 if j+1<n else 0xfffffff)
                f.seek((DATA+c-2)*512);f.write(b[j*512:(j+1)*512].ljust(512,b"\0"));c+=1
        for lba,b in ((DATA,root),(32,fat),(1056,fat)):
            f.seek(lba*512);f.write(b)

def test(mode):
    with tempfile.TemporaryDirectory(prefix="ghost-audio-") as work:
        path=Path(work);capture=path/"capture.wav";disk=path/"audio.raw";fixture(disk)
        before=hashlib.sha256(disk.read_bytes()).digest()
        cmd=["qemu-system-x86_64","-machine","q35","-accel","kvm","-cpu","host","-smp","1","-m","128",
             "-nodefaults","-display","none","-serial","stdio","-monitor","none","-nic","none","-no-reboot",
             "-cdrom",str(IMAGE),"-boot","d","-audiodev",f"wav,id=audio,path={capture},out.frequency=48000,out.channels=2,out.format=s16",
             "-device","intel-hda,id=hda","-device","hda-output,bus=hda.0,audiodev=audio",
             "-device","qemu-xhci,id=xhci,p3=0,p2=4","-drive",f"if=none,id=media,format=raw,file={disk}",
             "-device","usb-storage,bus=xhci.0,port=1,drive=media"]
        if mode=="UEFI":
            shutil.copyfile(FIRMWARE/"OVMF_VARS.4m.fd",path/"vars.fd")
            cmd+=["-drive",f"if=pflash,format=raw,readonly=on,file={FIRMWARE/'OVMF_CODE.4m.fd'}",
                  "-drive",f"if=pflash,format=raw,file={path/'vars.fd'}"]
        p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=0)
        pending=bytearray();transcript=bytearray()
        def receive(marker,timeout=20):
            deadline=time.monotonic()+timeout
            while marker not in pending:
                left=deadline-time.monotonic()
                if left<=0 or not select.select([p.stdout],[],[],left)[0]:raise AssertionError((mode,marker,bytes(transcript[-2500:])))
                b=os.read(p.stdout.fileno(),4096)
                if not b:raise AssertionError((mode,"exit",bytes(transcript[-2500:])))
                pending.extend(b);transcript.extend(b)
                if len(transcript)>1024*1024:raise AssertionError("oversized log")
            end=pending.index(marker)+len(marker);b=bytes(pending[:end]);del pending[:end];return b
        def command(line,expected):
            p.stdin.write(line+b"\r");r=receive(PROMPT)
            assert expected in r,(mode,line,r);return r
        try:
            boot=receive(PROMPT,60)
            assert b"GHOST_NATIVE_AUDIO_OK" in boot and b"version=0.0.33 arch=x86_64" in boot,boot
            command(b"audio",b"HDA: active (polling)\r\n")
            command(b"mount",b"\r\nok\r\n")
            for name in (b"mono",b"stereo",b"bad"):
                command(b"import /"+name+b".wav /tmp/"+name,b"\r\nok\r\n")
            command(b"play /tmp/bad",b"error -22\r\n")
            command(b"volume 101",b"error -22\r\n")
            command(b"volume 100",b"\r\nok\r\n")
            command(b"tone",b"\r\nok\r\n")
            command(b"play /tmp/mono",b"\r\nok\r\n")
            command(b"volume 25",b"\r\nok\r\n")
            command(b"play /tmp/mono",b"\r\nok\r\n")
            command(b"volume 0",b"\r\nok\r\n")
            command(b"play /tmp/mono",b"\r\nok\r\n")
            command(b"volume 100",b"\r\nok\r\n")
            command(b"play /tmp/stereo",b"\r\nok\r\n")
            command(b"audio",b"Audio plays: 5\r\n")
            command(b"audio",b"Audio errors: 0\r\n")
            command(b"run /bin/hello",b"exit 0\r\n")
            p.stdin.write(b"halt\r");receive(b"GhostOS halted\r\n")
        finally:
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()
        assert hashlib.sha256(disk.read_bytes()).digest()==before
        # QEMU's WAV backend may leave RIFF/data sizes zero on SIGTERM.
        # Check the fixed PCM header and analyze the complete sample bytes.
        captured=capture.read_bytes()
        assert captured[:4]==b"RIFF" and captured[8:16]==b"WAVEfmt "
        assert captured[36:40]==b"data" and len(captured)>44
        fmt=struct.unpack_from("<IHHIIHH",captured,16)
        assert fmt==(16,1,2,48000,192000,4,16),fmt
        rate=fmt[3];raw=captured[44:]
        assert len(raw)%4==0
        interleaved=struct.unpack("<%dh"%(len(raw)//2),raw)
        samples=interleaved[::2];right=interleaved[1::2]
        print(mode,"capture",rate,len(samples),"peak",max(map(abs,samples),default=0),flush=True)
        # Analyze 20 ms windows. Distinct tones and amplitudes must appear
        # in the actual output, rather than relying on guest status messages.
        step=rate//50
        def amplitude(block,hz):
            a=sum(v*math.cos(2*math.pi*hz*i/rate) for i,v in enumerate(block))
            b=sum(v*math.sin(2*math.pi*hz*i/rate) for i,v in enumerate(block))
            return 2*math.hypot(a,b)/len(block)
        measures=[tuple(amplitude(samples[i:i+step],hz) for hz in (440,660,880)) for i in range(0,len(samples)-step,step)]
        print(mode,"peaks",tuple(round(max(m[j] for m in measures)) for j in range(3)),flush=True)
        assert any(m[0]>1000 and m[0]>5*m[1] for m in measures)
        assert sum(m[1]>7000 for m in measures)>=2
        assert sum(1500<m[1]<3500 and m[1]>5*m[0] and m[1]>5*m[2] for m in measures)>=2
        assert sum(m[2]>6000 for m in measures)>=2
        stereo=[i for i,m in enumerate(measures) if m[2]>6000]
        assert any(amplitude(right[i*step:(i+1)*step],990)>6000 and
                   amplitude(right[i*step:(i+1)*step],880)<2000 for i in stereo)
        # The muted mono clip occurs between the 25% mono and stereo clips.
        # Require a sustained silence between the two audible sections.
        quarter=[i for i,m in enumerate(measures) if 1500<m[1]<3500 and m[1]>5*m[0] and m[1]>5*m[2]]
        assert stereo[0]-quarter[-1]>=5
        assert sum(max(map(abs,samples[i*step:(i+1)*step]))<=1
                   for i in range(quarter[-1]+1,stereo[0]))>=5
        print(mode,"HDA tone, WAV mono/stereo, 48/44.1 kHz, volume, malformed WAV, USB coexistence PASS",flush=True)

if __name__=="__main__":
    if os.geteuid()==0 or not os.access("/dev/kvm",os.R_OK|os.W_OK):raise SystemExit("Ordinary user with KVM required")
    subprocess.run(["make","iso"],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    before=hashlib.sha256(IMAGE.read_bytes()).digest()
    for mode in ("BIOS","UEFI"):test(mode)
    assert hashlib.sha256(IMAGE.read_bytes()).digest()==before
