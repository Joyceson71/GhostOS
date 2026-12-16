#!/usr/bin/env python3
"""Reconstruct a numbered release ISO in a new directory and verify every byte."""
import argparse
import hashlib
from pathlib import Path
import re
import shutil
import tempfile

LINE = re.compile(r"([0-9a-f]{64})  ([A-Za-z0-9._-]+)")

def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def manifest(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Missing regular manifest: {path}")
    rows = []
    for line in path.read_text().splitlines():
        match = LINE.fullmatch(line)
        if not match:
            raise ValueError(f"Malformed checksum manifest: {path}")
        digest, name = match.groups()
        if name in (".", "..") or any(name == old for _, old in rows):
            raise ValueError("Unsafe or duplicate checksum filename")
        rows.append((digest, name))
    if not rows:
        raise ValueError("Empty manifest")
    return rows

def verify(directory):
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("Expected regular release directory")
    sums = manifest(directory/"SHA256SUMS")
    if len(sums) != 1 or not sums[0][1].endswith(".iso"):
        raise ValueError("Expected one ISO checksum")
    digest, iso = sums[0]
    parts = manifest(directory/"SHA256PARTS")
    if len(parts) > 100:
        raise ValueError("Too many ISO parts")
    names = [f"{iso}.part-{i:02d}" for i in range(len(parts))]
    if [name for _, name in parts] != names or sorted(p.name for p in directory.glob(iso+".part-*")) != names:
        raise ValueError("Missing, extra or out-of-order ISO parts")
    total = 0
    with tempfile.TemporaryDirectory(prefix=".reconstruct-", dir=directory) as tmp:
        target = Path(tmp)/iso
        with target.open("xb") as stream:
            for expected, name in parts:
                path = directory/name
                if path.is_symlink() or not path.is_file() or not path.stat().st_size:
                    raise ValueError(f"Invalid ISO part: {name}")
                if sha(path) != expected:
                    raise ValueError(f"Part checksum mismatch: {name}")
                total += path.stat().st_size
                with path.open("rb") as part:
                    shutil.copyfileobj(part, stream)
        if target.stat().st_size != total or sha(target) != digest:
            raise ValueError("Reconstructed ISO checksum mismatch")
    print(f"Reconstructed {iso}: {len(parts)} parts, {total} bytes, SHA-256 {digest}")
    return total, digest

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    args=parser.parse_args()
    try:verify(args.directory)
    except (OSError,ValueError) as exc:parser.exit(1,f"Release reconstruction: {exc}\n")
