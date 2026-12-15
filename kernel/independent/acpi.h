#ifndef GHOST_ACPI_H
#define GHOST_ACPI_H
#include <stdint.h>
int acpi_test(void);
int acpi_init(uint32_t info);
uint64_t acpi_dmar_base(void);
void acpi_ivrs_route_status(unsigned);
uint64_t acpi_ivrs_route_info(unsigned,unsigned *,unsigned *,unsigned *);
uint64_t acpi_ivrs_device(unsigned,unsigned *,unsigned *);
uint64_t acpi_dmar_device(unsigned sid);
void acpi_status(void);
void acpi_cpu_power_status(void);
void acpi_cpus(void);
int acpi_apic_test(void);
int acpi_timer_test(void);
int acpi_power(unsigned reboot);
uintptr_t acpi_local_apic(void);
unsigned acpi_cpu_ids(unsigned *ids,unsigned cap);
void apic_interrupt(void);
void apic_irq_entry(void);
void apic_spurious_entry(void);
#endif
