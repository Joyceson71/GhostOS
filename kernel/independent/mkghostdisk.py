#!/usr/bin/env python3
"""Create a new disposable GhostFS raw image. Never overwrite an existing path."""
import argparse
from pathlib import Path

def create(path):
    with Path(path).open("xb") as f:
        f.write(b"GHOSTFS1-VOLUME\0" + bytes(496))
        f.truncate(2*1024*1024)

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("image", type=Path)
    create(p.parse_args().image)
