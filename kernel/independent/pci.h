#ifndef GHOST_PCI_H
#define GHOST_PCI_H
#include <stdint.h>
struct pci_device {uint8_t bus,slot,fn;};
struct pci_driver {
    uint16_t vendor,device;
    int (*probe)(struct pci_device);
};
uint32_t pci_read(struct pci_device d,unsigned off);
void pci_command(struct pci_device d,uint16_t value);
void pci_write(struct pci_device d,unsigned off,uint32_t value);
int pci_scan(void);
unsigned pci_count(void);
int pci_bus_zero_only(void);
int pci_has_vga(void);
int pci_bind(const struct pci_driver *driver);
int pci_bind_isolated(const struct pci_driver *driver);
unsigned pci_bound_count(void);
void pci_inventory(void);
void pci_ivrs_diagnostics(void);
int pci_is_kvm(void);
#endif
