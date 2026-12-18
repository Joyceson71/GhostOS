"""Run the Rust domain planner against real inspector output from synthetic IVRS."""
from pathlib import Path
import struct
import subprocess
import sys
import tempfile


def unit(segment, base, entries):
    block = bytearray(24)
    struct.pack_into("<BBHHHQH", block, 0, 0x10, 0, 24 + len(entries), 2, 64, base, segment)
    return block + entries


def alias(source, target):
    return struct.pack("<BHBxHx", 0x42, source, 0, target)


with tempfile.TemporaryDirectory() as temp:
    path = Path(temp) / "test.ivrs"
    table = bytearray(48)
    table[:4] = b"IVRS"
    direct = struct.pack("<BHB", 2, 0x300, 0)
    table += unit(0, 0xfed80000, direct + alias(0xfffe, 0x300) + alias(0xffff, 0xfffe))
    table += unit(1, 0xfedc0000, direct)
    struct.pack_into("<I", table, 4, len(table))
    table[9] = -sum(table) & 255
    path.write_bytes(table)

    def run(*args):
        return subprocess.run([sys.argv[1], path, *args], capture_output=True, text=True)

    result = run("0:300=7", "0:fffe=7", "0:ffff=7", "1:300=8")
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "segment=0000 controller=0002 effective=0300 domain=7",
        "segment=0001 controller=0002 effective=0300 domain=8",
    ]
    for args in [("0:ffff=5", "0:300=6"), ("0:300=0",), ("0:300=65536",),
                 ("0:300=7", "0:300=7"), ("0:10000=1",), ("0:999=1",)]:
        result = run(*args)
        assert result.returncode and not result.stdout, args
    table[9] ^= 1
    path.write_bytes(table)
    result = run("0:300=7")
    assert result.returncode and not result.stdout
    print("IVRS alias, segment, rejection and atomic output tests PASS")
