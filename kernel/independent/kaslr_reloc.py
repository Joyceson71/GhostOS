"""Build-time relocation manifest for the trusted, freestanding x86-64 kernel.

Only loaded absolute 32S/64 references to the linked high image are slid.
All PC-relative relocations must remain within the same address domain.
Reject unknown types, overlapping sites, and overflowing expressions.
"""
import struct
import sys
from pathlib import Path

BASE = 0xFFFFFFFF80000000
LIMIT = 0x1000000
MASK = (1 << 64) - 1
SLIDE_MAX = 255 << 21

def require(ok, message):
    if not ok:
        raise ValueError(message)

def patch(path):
    data = bytearray(path.read_bytes())
    require(data[:6] == b"\x7fELF\x02\x01", "ELF64 little endian required")
    header = struct.unpack_from("<16sHHIQQQIHHHHHH", data)
    require(header[1:3] == (2, 62), "x86-64 ET_EXEC required")
    shoff, shentsize, shnum, names_idx = header[6], header[11], header[12], header[13]
    require(shentsize == 64 and 0 < names_idx < shnum, "bad section headers")
    sections = [struct.unpack_from("<IIQQQQIIQQ", data, shoff + i * 64) for i in range(shnum)]
    names = sections[names_idx]
    strings = data[names[4]:names[4]+names[5]]
    def name(section):
        pos = section[0]
        return bytes(strings[pos:strings.index(0, pos)]).decode("ascii")
    def high(value):
        return BASE <= value <= BASE + LIMIT
    manifests = [s for s in sections if name(s) == ".kaslr"]
    require(len(manifests) == 1, "missing relocation manifest")
    table = manifests[0]
    require(table[5] == 32768 and table[3] < LIMIT, "bad manifest capacity")
    entries = []
    ranges = []
    for sec in sections:
        if sec[1] != 4:  # SHT_RELA
            continue
        dst, symbols = sections[sec[7]], sections[sec[6]]
        if not dst[2] & 2:  # SHF_ALLOC
            continue
        require(dst[1] != 8 and sec[9] == 24 and symbols[9] == 24, "unsupported relocation section")
        for pos in range(sec[4], sec[4] + sec[5], 24):
            addr, info, addend = struct.unpack_from("<QQq", data, pos)
            sym, typ = info >> 32, info & 0xFFFFFFFF
            require(typ in (1, 2, 4, 10, 11), f"unsupported relocation type {typ}")
            _, _, _, shndx, value, _ = struct.unpack_from("<IBBHQQ", data, symbols[4]+sym*24)
            require(shndx != 0, "undefined relocation symbol")
            width = 8 if typ == 1 else 4
            off = addr - dst[3]
            require(0 <= off <= dst[5] - width, "relocation outside section")
            if typ in (2, 4):
                require(high(addr) == high(value), "cross-domain PC-relative relocation")
                continue
            if not high(value):
                continue
            require(typ in (1, 11), "unsupported high absolute relocation")
            target = (value + addend) & MASK
            # Compilers may encode symbol plus a large negative addend for indexed addressing.
            require(target + SLIDE_MAX <= MASK, "relocation overflow")
            actual = int.from_bytes(data[dst[4]+off:dst[4]+off+width], "little")
            require(actual == target & ((1 << (width*8))-1), "unexpected linked relocation value")
            require(width == 8 or target >= 0xffffffff80000000 and target+SLIDE_MAX <= MASK, "32S overflow")
            phys = addr - BASE if high(addr) else addr
            require(0x100000 <= phys <= LIMIT-width, "invalid patch address")
            require(not (table[3] <= phys < table[3]+table[5]), "relocation inside manifest")
            entries.append(phys | (0x80000000 if width == 8 else 0))
            ranges.append((phys, phys+width))
    ranges.sort()
    require(all(a[1] <= b[0] for a,b in zip(ranges,ranges[1:])), "overlapping relocations")
    require(0 < len(entries) <= 8191, "manifest size exceeded")
    payload = struct.pack("<I", len(entries)) + struct.pack("<"+"I"*len(entries), *sorted(entries, key=lambda x: x & 0x7fffffff))
    data[table[4]:table[4]+table[5]] = payload.ljust(table[5], b"\0")
    path.write_bytes(data)
    print(f"KASLR: {len(entries)} validated absolute relocation sites")

if __name__ == "__main__":
    patch(Path(sys.argv[1]))

