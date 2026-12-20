#ifndef GHOST_IOMMU_H
#define GHOST_IOMMU_H
#include "pci.h"
#include <stdint.h>
struct dma_buffer {uintptr_t cpu,iova;uint64_t token;};
#define DMA_BATCH_MAX 8u
/* QEMU lab capacity; physical activation remains disabled. */
#define DMA_LAB_LEAF_PAGES 512u
#define DMA_LAB_LEAVES 2u
#define DMA_LAB_SLOTS (DMA_LAB_LEAVES*DMA_LAB_LEAF_PAGES)
int iommu_buffer_alloc_batch(struct pci_device,const unsigned *,struct dma_buffer *,unsigned);
/* Contiguous device virtual addresses, not necessarily contiguous RAM.
 * Alignment and optional boundary are measured in pages. */
int iommu_buffer_alloc_extent(struct pci_device,const unsigned *,struct dma_buffer *,unsigned,unsigned,unsigned);
int iommu_buffer_free_batch(struct pci_device,const struct dma_buffer *,unsigned);
int iommu_buffer_alloc(struct pci_device,unsigned,struct dma_buffer *);
int iommu_buffer_free(struct pci_device,const struct dma_buffer *);
struct dma_page {const volatile void *base;unsigned permissions;};
int iommu_nvme_domain(struct pci_device,const struct dma_page *,unsigned);
int iommu_usb_domain(struct pci_device,const struct dma_page *,unsigned);
int iommu_can_bind(unsigned);
int iommu_recovery_allowed(struct pci_device);
int iommu_suspend_page(struct pci_device,const volatile void *);
int iommu_resume_page(struct pci_device,const volatile void *);
void iommu_device_stopped(struct pci_device);
unsigned iommu_locked(void);
unsigned iommu_active(void);
unsigned iommu_fault_pending(struct pci_device);
int iommu_write_fault(struct pci_device,uintptr_t);
void iommu_status(void);
#endif

