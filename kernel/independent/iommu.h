#ifndef GHOST_IOMMU_H
#define GHOST_IOMMU_H
#include "pci.h"
#include <stdint.h>
struct dma_page {const volatile void *base;unsigned permissions;};
int iommu_nvme_domain(struct pci_device,const struct dma_page *,unsigned);
int iommu_usb_domain(struct pci_device,const struct dma_page *,unsigned);
void iommu_device_stopped(void);
unsigned iommu_locked(void);
unsigned iommu_active(void);
unsigned iommu_fault_pending(void);
int iommu_write_fault(uintptr_t);
void iommu_status(void);
#endif

