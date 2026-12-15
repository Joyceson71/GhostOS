#!/usr/bin/env python3
"""Offline regular-file installer, staged upgrade and full-image rollback."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import stat
import struct
import tempfile
import uuid
import zlib
from mksystem import (create, ESP_FIRST, ESP_COUNT, ROOT_FIRST, ROOT_COUNT,
                      ROOT_TYPE, DISK_SECTORS, SECTOR)

def regular(path):
    p=Path(path)
    if p.is_symlink() or not stat.S_ISREG(p.stat().st_mode):raise ValueError("regular files only")
    return p.resolve(strict=True)
def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def destination(path):
    p=Path(path).absolute()
    if p.exists() or p.is_symlink():raise FileExistsError(p)
    return p
def verify(path):
    """Validate the exact GhostOS system-image layout and both GPT copies."""
    p=regular(path)
    if p.stat().st_size!=DISK_SECTORS*SECTOR:raise ValueError("unexpected disk size")
    with p.open("rb") as f:
        m=f.read(SECTOR)
        if m[510:]!=b"\x55\xaa" or m[450]!=0xee or struct.unpack_from("<II",m,454)!=(1,DISK_SECTORS-1) or any(m[462:510]):
            raise ValueError("invalid protective MBR")
        def table(lba,other,entries):
            f.seek(lba*SECTOR);h=f.read(SECTOR)
            if h[:8]!=b"EFI PART" or struct.unpack_from("<II",h,8)!=(0x10000,92):raise ValueError("invalid GPT header")
            crc=struct.unpack_from("<I",h,16)[0]
            if zlib.crc32(h[:16]+bytes(4)+h[20:92])!=crc or any(h[20:24]):raise ValueError("invalid GPT CRC")
            if struct.unpack_from("<QQQQ",h,24)!=(lba,other,34,DISK_SECTORS-34):raise ValueError("unexpected GPT geometry")
            start,n,size,crc=struct.unpack_from("<QIII",h,72)
            if (start,n,size)!=(entries,128,128):raise ValueError("unexpected GPT entry layout")
            f.seek(start*SECTOR);b=f.read(n*size)
            if len(b)!=n*size or zlib.crc32(b)!=crc:raise ValueError("invalid GPT entry CRC")
            return h[56:72],b
        a=table(1,DISK_SECTORS-1,2);b=table(DISK_SECTORS-1,1,DISK_SECTORS-33)
        if a!=b or not any(a[0]):raise ValueError("inconsistent GPT")
        e=a[1]
        if any(e[256:]):raise ValueError("unexpected partition")
        for offset,typ,start,count in ((0,"c12a7328-f81f-11d2-ba4b-00a0c93ec93b",ESP_FIRST,ESP_COUNT),
             (128,ROOT_TYPE,ROOT_FIRST,ROOT_COUNT)):
            if e[offset:offset+16]!=uuid.UUID(typ).bytes_le or struct.unpack_from("<QQ",e,offset+32)!=(start,start+count-1):
                raise ValueError("unexpected partition")
            if not any(e[offset+16:offset+32]):raise ValueError("zero partition UUID")
        if e[16:32]==e[144:160]:raise ValueError("duplicate partition UUID")
        f.seek(ROOT_FIRST*SECTOR);root=f.read(ROOT_COUNT*SECTOR)
        if root[:512]!=b"GHOSTFS1-VOLUME\0"+bytes(496):raise ValueError("invalid volume magic")
        return uuid.UUID(bytes_le=e[144:160]),root
def checked(path,expected):
    p=regular(path);actual=digest(p)
    if actual.lower()!=expected.lower():raise ValueError("SHA-256 mismatch")
    return p
def publish_copy(source,output,expected):
    output=destination(output);source=checked(source,expected);verify(source)
    with tempfile.TemporaryDirectory(prefix=".ghost-install-",dir=output.parent) as d:
        tmp=Path(d)/"image.raw";shutil.copyfile(source,tmp)
        if digest(tmp)!=expected.lower() or digest(source)!=expected.lower():raise ValueError("source changed")
        verify(tmp)
        with tmp.open("rb") as f:os.fsync(f.fileno())
        os.link(tmp,output)
    print(f"{digest(output)}  {output}",flush=True)
def stage(source,output,expected,kernel,graphics=None):
    output=destination(output);source=checked(source,expected)
    ident,root=verify(source)
    with tempfile.TemporaryDirectory(prefix=".ghost-upgrade-",dir=output.parent) as d:
        tmp=Path(d)/"candidate.raw"
        create(kernel,tmp,graphics=graphics,root_id=ident)
        with tmp.open("r+b") as f:
            f.seek(ROOT_FIRST*SECTOR);f.write(root);f.flush();os.fsync(f.fileno())
        if verify(tmp)!=(ident,root) or digest(source)!=expected.lower():raise ValueError("root preservation or source check failed")
        os.link(tmp,output)
    print(f"{digest(output)}  {output}",flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    for name in ("install","rollback","stage"):
        a=sub.add_parser(name)
        a.add_argument("source",type=Path);a.add_argument("output",type=Path)
        a.add_argument("--sha256",required=True)
        if name=="stage":
            a.add_argument("--kernel",required=True,type=Path);a.add_argument("--graphics",type=Path)
    a=p.parse_args()
    if a.action=="stage":stage(a.source,a.output,a.sha256,a.kernel,a.graphics)
    else:publish_copy(a.source,a.output,a.sha256)

