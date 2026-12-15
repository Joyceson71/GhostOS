#!/usr/bin/env python3
"""Read-only native-kernel deployment preflight on the currently running Linux host."""
import json
from pathlib import Path

PCI=Path("/sys/bus/pci/devices")
def read(p):
    try:return p.read_text().strip()
    except OSError:return None

# Current native driver bindings (not a Linux driver compatibility table).
bindings={
    "0108":{"1b36:0010":"QEMU NVMe; KVM-only"},
    "0106":{"8086:2922":"AHCI inspection; KVM-only"},
    "0100":{"1af4:1001":"legacy VirtIO block"},
    "0200":{"1af4:1000":"legacy VirtIO Ethernet"},
    "0280":{},
    "0c03":{"1b36:000d":"QEMU xHCI"},
    "0403":{"8086:2668":"QEMU HDA"},
}
classes={"0108":"NVMe","0106":"SATA","0100":"storage","0200":"Ethernet","0280":"Wi-Fi",
         "0c03":"USB","0403":"audio","0480":"multimedia","0300":"display","0302":"display"}
devices=[]
for p in sorted(PCI.iterdir()):
    cls=read(p/"class");v=read(p/"vendor");d=read(p/"device")
    if not cls or not v or not d:continue
    cls=cls[2:6]
    if cls not in classes:continue
    ident=v[2:]+":"+d[2:]
    support=bindings.get(cls,{}).get(ident)
    if cls in ("0300","0302"):support="firmware framebuffer only; no native GPU acceleration"
    devices.append({"class":classes[cls],"pci_id":ident,"native_binding":support or "no current binding"})
secure=None
for p in Path("/sys/firmware/efi/efivars").glob("SecureBoot-*"):
    try:
        b=p.read_bytes()
        if len(b)==5 and b[4] in (0,1):secure=bool(b[4])
    except OSError:pass
media=[]
for p in sorted(Path("/sys/block").glob("nvme*n*")):
    media.append({"name":p.name,"logical_sector":read(p/"queue/logical_block_size"),
                  "physical_sector":read(p/"queue/physical_block_size")})
report={
    "scope":"Linux host inventory only; not native execution evidence",
    "native_physical_dma_activation":"blocked until native IOMMU and hardware qualification",
    "firmware_iommu_tables":[x for x in ("IVRS","DMAR") if (Path("/sys/firmware/acpi/tables")/x).exists()],
    "linux_iommu_groups":len(list(Path("/sys/kernel/iommu_groups").glob("[0-9]*"))),
    "system":read(Path("/sys/class/dmi/id/product_name")),
    "uefi":Path("/sys/firmware/efi").is_dir(),"secure_boot_enabled":secure,
    "devices":devices,"nvme_media":media,
    "deployment_ready":False,
    "blocking_gates":[
        "Physical driver binding, DMA safety, storage flush/recovery and boot validation",
        "Physical input, network, display, suspend/resume and thermal validation",
        "Authenticated userspace, package/update/recovery infrastructure",
        "Linux application replacement or compatibility plan",
        "Verified backup and reversible installation on separate media",
    ],
}
print(json.dumps(report,indent=2))

