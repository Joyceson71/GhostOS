#!/bin/bash
# Reproducible bounded host-only ASan/UBSan/libFuzzer regression.
set -euo pipefail
cd "$(dirname "$0")"
make sdk-wide
make -C sdk BUILD="$PWD/build/sdk" runtime-link-examples isolation-example
mkdir -p build/elf-fuzz
work=$(mktemp -d "$PWD/build/elf-fuzz/run.XXXXXXXX")
mkdir "$work/corpus"
python3 - "$work/corpus" <<'PY'
from pathlib import Path
import struct,sys
out=Path(sys.argv[1]);base=Path("build/sdk")
def read(n):return (base/n).read_bytes() if n else b""
for i,(app,a,b) in enumerate((("dynamic.elf","libghost.so",""),("wide.elf","",""),("isolation.elf","",""),("rtlink.elf","chain.so","libextra.so"),("rtlink.elf","chain.so","cycle.so"),("","chain.so","libextra.so"))):
    x,y,z=map(read,(app,a,b))
    (out/str(i)).write_bytes(struct.pack("<HH",len(x),len(y))+x+y+z)
PY
clang -g -O1 -fsanitize=fuzzer,address,undefined -fno-sanitize-recover=all elf.c tests/elf_fuzz.c -o "$work/fuzz"
ASAN_OPTIONS=detect_leaks=1 UBSAN_OPTIONS=halt_on_error=1 "$work/fuzz" -runs=20000 -seed=4039 -max_len=65536 -timeout=5 -artifact_prefix="$work/" "$work/corpus"
echo "ELF sanitizer fuzz PASS: 20000 runs"
