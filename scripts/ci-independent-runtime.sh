#!/usr/bin/env bash
# Dedicated Arch Linux KVM runner only. No host disk access or installation.
set -euo pipefail
cd "$(dirname "$0")/../kernel/independent"
[[ $EUID != 0 && -r /dev/kvm && -w /dev/kvm ]]
mkdir -p build/ci-evidence
build=$(mktemp -d "$PWD/build/ci-runtime.XXXXXXXX")
lab=$(mktemp -d "$PWD/build/ci-lab.XXXXXXXX")
make -j2 BUILD="$build" check iso graphics-iso baremetal-iso system-image 2>&1 | tee build/ci-evidence/compile.log
make -j2 HW_LAB=1 BUILD="$lab" hwlab-iso 2>&1 | tee build/ci-evidence/hwlab-build.log
BUILD_DIR="$build" python3 -B - <<'PYTEST' 2>&1 | tee build/ci-evidence/core-and-devices.log
from pathlib import Path
import os
import baremetal_smoke as b,native_storage_smoke as n,graphics_smoke as g,usb_smoke as u,network_smoke as net
base=Path(os.environ["BUILD_DIR"]);b.BUILD=base
n.IMAGE=net.IMAGE=base/"ghost-native.iso";g.IMAGE=u.IMAGE=base/"ghost-graphics.iso"
for mode in ("BIOS","UEFI"):
    b.boot(mode)
    b.boot(mode,amd=True)
    n.test(mode,("valid","valid"))
    g.test(mode)
    u.test(mode)
    net.test(mode)
PYTEST
python3 -B install_smoke.py "$build/ghost-system.raw" "$build/ghost-native.elf" "$build/ghost-graphics.elf" 2>&1 | tee build/ci-evidence/install.log
python3 -B multi_dma_smoke.py "$lab/ghost-hwlab.iso" 2>&1 | tee build/ci-evidence/multi-dma.log
bash smoke.sh 2>&1 | tee build/ci-evidence/defensive.log
sha256sum "$build"/*.iso "$build/ghost-system.raw" "$lab/ghost-hwlab.iso" > build/ci-evidence/SHA256SUMS
