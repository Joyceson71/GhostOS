#ifndef GHOST_PCI_H
#define GHOST_PCI_H
#include <stdint.h>
struct pci_device {uint8_t bus,slot,fn;};
uint32_t pci_read(struct pci_device d,unsigned off);
void pci_command(struct pci_device d,uint16_t value);
int pci_find_virtio_block(struct pci_device *out,unsigned *count);
#endif
